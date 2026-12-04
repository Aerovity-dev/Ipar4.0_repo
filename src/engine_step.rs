// CONTEXT: Applies the original game furnace step and its matching item consumption routine.
use crate::model::{Furnace, FurnaceRules, Item, Stack};

impl Furnace {
    pub(crate) fn planned_tick(&self, rules: &FurnaceRules) -> Option<Self> {
        if !self.valid() {
            return None;
        }
        let mut next = self.clone();
        let recipe = self.slots[0]
            .as_ref()
            .filter(|s| s.instance.is_none())
            .and_then(|s| rules.recipe(s.item.id()))
            .cloned();
        if next.recipe != recipe {
            next.recipe = recipe.clone();
            next.progress = 0;
        }
        let mut delta = std::collections::BTreeMap::new();
        let output = recipe
            .as_ref()
            .and_then(|r| Some(Stack::new(Item::from_id(&r.output)?, r.count)));
        let ready = output.as_ref().is_some_and(|out| {
            self.slots[2].as_ref().is_none_or(|old| {
                old.compatible(out)
                    && u32::from(old.count) + u32::from(out.count) <= u32::from(out.item.limit())
            })
        });
        if next.fuel_ticks == 0 && ready {
            if let Some(fuel) = &self.slots[1] {
                if fuel.instance.is_none() {
                    if let Some(ticks) = rules.fuels.get(fuel.item.id()) {
                        next.fuel_ticks = *ticks;
                        consume(&mut next.slots[1], &mut delta);
                    }
                }
            }
        }
        if next.fuel_ticks > 0 {
            next.fuel_ticks -= 1;
            if ready {
                next.progress += 1;
                if next.progress == recipe.as_ref()?.ticks {
                    let out = output?;
                    consume(&mut next.slots[0], &mut delta);
                    *delta.entry(out.item.id().to_string()).or_default() += i64::from(out.count);
                    next.slots[2] = Some(
                        out.with_count(out.count + next.slots[2].as_ref().map_or(0, |s| s.count)),
                    );
                    next.progress = 0;
                }
            }
        }
        if self.slots != next.slots {
            next.revision = self.revision.checked_add(1)?;
        }
        crate::inventory_plan::conserved_processing(&self.slots, &next.slots, &delta)
            .then_some(next)
    }
}
fn consume(slot: &mut Option<Stack>, delta: &mut std::collections::BTreeMap<String, i64>) {
    let stack = slot.take().expect("checked processing input");
    *delta.entry(stack.item.id().to_string()).or_default() -= 1;
    if stack.count > 1 {
        *slot = Some(stack.with_count(stack.count - 1));
    }
}
