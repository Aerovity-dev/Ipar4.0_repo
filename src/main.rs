// CONTEXT: Advances a preloaded furnace at 20 Hz and sends local UDP samples to the coursework monitor.
mod engine_step;
mod model;
use model::{inventory_plan, Furnace, FurnaceRules, Item, Stack};
use serde_json::json;
use std::error::Error;
use std::net::UdpSocket;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

fn main() -> Result<(), Box<dyn Error>> {
    let rules: FurnaceRules = serde_json::from_str(include_str!("../config/furnace.json"))?;
    let count = if std::env::args().skip(1).any(|s| s == "--verify") {
        1
    } else {
        3
    };
    let mut cell = Furnace::default();
    cell.slots[0] = Some(Stack::new(Item::from_id("core:iron_ore").unwrap(), count));
    cell.slots[1] = Some(Stack::new(Item::from_id("core:coal").unwrap(), 1));
    let udp = UdpSocket::bind(("127.0.0.1", 0))?;
    let mut next = Instant::now();
    for tick in 1u64.. {
        cell = cell
            .planned_tick(&rules)
            .ok_or("invalid furnace transition")?;
        if tick % 5 == 1 {
            let count = |slot: &Option<Stack>| slot.as_ref().map_or(0, |s| s.count);
            let [ore, coal, output] = cell.slots.each_ref();
            let blocked = cell.recipe.as_ref().is_some_and(|r| {
                output.as_ref().is_some_and(|s| {
                    s.item.id() != r.output
                        || s.instance.is_some()
                        || u32::from(s.count) + u32::from(r.count) > u32::from(s.item.limit())
                })
            });
            let frame = json!({
                "version": 1, "tick": tick, "cell": [0,0,0],
                "captured_ms": SystemTime::now().duration_since(UNIX_EPOCH)?.as_millis() as u64,
                "fuel_ticks": cell.fuel_ticks, "progress_ticks": cell.progress,
                "recipe_ticks": cell.recipe.as_ref().map_or(0, |r| r.ticks),
                "input_count": count(ore), "coal_count": count(coal), "output_count": count(output),
                "blocked": blocked,
            });
            udp.send_to(&serde_json::to_vec(&frame)?, ("127.0.0.1", 17741))?;
        }
        next += Duration::from_millis(50);
        std::thread::sleep(next.saturating_duration_since(Instant::now()));
    }
    Ok(())
}
