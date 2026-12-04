// CONTEXT: Supplies the ordinary inventory slots and recipe lookup for one standalone furnace.
use serde::Deserialize;
use std::collections::BTreeMap;

#[derive(Clone, PartialEq, Eq)]
pub struct Item(String);

impl Item {
    pub fn from_id(id: &str) -> Option<Self> {
        match id {
            "core:coal" | "core:copper_ore" | "core:copper_ingot" | "core:iron_ore"
            | "core:iron_ingot" | "core:gold_ore" | "core:gold_ingot" => Some(Self(id.into())),
            _ => None,
        }
    }

    pub fn id(&self) -> &str {
        &self.0
    }
    pub fn limit(&self) -> u16 {
        64
    }
}

#[derive(Clone, PartialEq, Eq)]
pub struct Stack {
    pub item: Item,
    pub count: u16,
    pub instance: Option<()>,
}

impl Stack {
    pub fn new(item: Item, count: u16) -> Self {
        Self {
            item,
            count,
            instance: None,
        }
    }
    pub fn compatible(&self, other: &Self) -> bool {
        self.item == other.item && self.instance.is_none() && other.instance.is_none()
    }
    pub fn with_count(&self, count: u16) -> Self {
        Self {
            count,
            ..self.clone()
        }
    }
}

#[derive(Clone, PartialEq, Eq, Deserialize)]
pub struct Recipe {
    pub input: String,
    pub output: String,
    pub count: u16,
    pub ticks: u32,
}

#[derive(Deserialize)]
pub struct FurnaceRules {
    recipes: Vec<Recipe>,
    pub fuels: BTreeMap<String, u32>,
}

impl FurnaceRules {
    pub fn recipe(&self, id: &str) -> Option<&Recipe> {
        self.recipes.iter().find(|r| r.input == id)
    }
}

#[derive(Clone, Default)]
pub struct Furnace {
    pub slots: [Option<Stack>; 3],
    pub revision: u64,
    pub fuel_ticks: u32,
    pub progress: u32,
    pub recipe: Option<Recipe>,
}

impl Furnace {
    pub fn valid(&self) -> bool {
        self.fuel_ticks <= 72_000
            && self
                .slots
                .iter()
                .flatten()
                .all(|s| s.instance.is_none() && s.count > 0 && s.count <= s.item.limit())
            && self
                .recipe
                .as_ref()
                .map_or_else(|| self.progress == 0, |r| self.progress < r.ticks)
    }
}

pub mod inventory_plan {
    use super::*;
    pub fn conserved_processing(
        before: &[Option<Stack>; 3],
        after: &[Option<Stack>; 3],
        expected: &BTreeMap<String, i64>,
    ) -> bool {
        let mut observed = BTreeMap::<String, i64>::new();
        for (slots, sign) in [(before, -1), (after, 1)] {
            for s in slots.iter().flatten() {
                *observed.entry(s.item.id().to_owned()).or_default() += sign * i64::from(s.count);
            }
        }
        observed.retain(|_, count| *count != 0);
        observed == *expected
    }
}
