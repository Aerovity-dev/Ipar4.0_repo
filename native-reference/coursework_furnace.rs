// CONTEXT: Sets up the isolated coursework furnace and emits detached readings on loopback.
use game_simulation::{Block, Furnace, Item, Simulation, Stack};
use glam::{DVec3, IVec3};
use std::{
    net::{Ipv4Addr, UdpSocket},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

const BRIDGE_PORT: u16 = 17_741;
const SAMPLE_INTERVAL: Duration = Duration::from_millis(250);

pub(super) struct Telemetry {
    socket: UdpSocket,
    position: IVec3,
    next_sample: Instant,
}

impl Telemetry {
    pub(super) fn start(sim: &mut Simulation, player_id: &str) -> Result<Option<Self>, String> {
        let mode = match std::env::var("GAME_IPAR40_MODE") {
            Ok(mode) => mode,
            Err(std::env::VarError::NotPresent) => return Ok(None),
            Err(error) => return Err(error.to_string()),
        };
        let verification = match mode.as_str() {
            "interactive" => false,
            "verify" => true,
            _ => return Err("Invalid coursework furnace mode".into()),
        };

        let feet = sim
            .player(player_id)
            .ok_or("Demo player missing")?
            .feet
            .floor()
            .as_ivec3();
        let position = feet - 3 * IVec3::Z;
        sim.dimension.world.set_batch((-2..=2).flat_map(|x| {
            (-5..=2).flat_map(move |z| {
                (-1..=3).map(move |y| {
                    let block = if y == -1 { Block::Stone } else { Block::Air };
                    (feet + IVec3::new(x, y, z), block)
                })
            })
        }));
        sim.dimension.world.set(position, Block::Furnace);
        let id = sim
            .dimension
            .items
            .allocate_container_id()
            .map_err(str::to_owned)?;
        let mut furnace = Furnace::empty(id, position);
        let ore = Item::from_id("core:iron_ore").ok_or("Demo iron ore missing")?;
        let coal = Item::from_id("core:coal").ok_or("Demo coal missing")?;
        if verification {
            furnace.slots[0] = Some(Stack::new(ore, 1));
            furnace.slots[1] = Some(Stack::new(coal, 1));
        } else {
            let inventory = sim
                .inventory_mut(player_id)
                .ok_or("Demo inventory missing")?;
            inventory.slots[0] = Some(Stack::new(ore, 3));
            inventory.slots[1] = Some(Stack::new(coal, 1));
        }
        sim.dimension
            .items
            .furnaces
            .push_in(&mut sim.dimension.entities, furnace);
        {
            let mut player = sim.player_mut(player_id).ok_or("Demo player missing")?;
            player.feet = feet.as_dvec3() + DVec3::new(0.5, 0., 0.5);
            let aim = position.as_dvec3() + DVec3::new(0.5, 0.4, 0.8) - player.eye();
            player.yaw = aim.x.atan2(-aim.z);
            player.pitch = (aim.y / aim.length()).asin();
        }
        sim.calendar.set_time(12, 0).map_err(str::to_owned)?;
        sim.calendar.set_running(false);

        let socket = UdpSocket::bind((Ipv4Addr::LOCALHOST, 0)).map_err(|e| e.to_string())?;
        socket.set_nonblocking(true).map_err(|e| e.to_string())?;
        Ok(Some(Self {
            socket,
            position,
            next_sample: Instant::now(),
        }))
    }

    pub(super) fn publish(&mut self, sim: &Simulation, now: Instant) {
        if now < self.next_sample {
            return;
        }
        self.next_sample = now + SAMPLE_INTERVAL;
        let dimension = &sim.dimension;
        let Some(furnace) = dimension
            .items
            .furnaces
            .at_position_in(&dimension.entities, self.position)
        else {
            return;
        };
        let [input, fuel, output] = furnace.slots.each_ref();
        let recipe = furnace.recipe.as_ref();
        let blocked = recipe.is_some_and(|r| {
            output.as_ref().is_some_and(|slot| {
                slot.item.id() != r.output
                    || slot.instance.is_some()
                    || u32::from(slot.count) + u32::from(r.count) > u32::from(slot.item.limit())
            })
        });
        let count = |slot: &Option<Stack>| slot.as_ref().map_or(0, |stack| stack.count);
        let captured_ms = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_or(0, |value| value.as_millis() as u64);
        let sample = serde_json::json!({
            "version": 1,
            "tick": sim.ticks,
            "cell": self.position.to_array(),
            "captured_ms": captured_ms,
            "fuel_ticks": furnace.fuel_ticks,
            "coal_count": count(fuel),
            "progress_ticks": furnace.progress,
            "recipe_ticks": recipe.map_or(0, |r| r.ticks),
            "input_count": count(input),
            "output_count": count(output),
            "blocked": blocked,
        });
        if let Ok(bytes) = serde_json::to_vec(&sample) {
            let _ = self
                .socket
                .send_to(&bytes, (Ipv4Addr::LOCALHOST, BRIDGE_PORT));
        }
    }
}
