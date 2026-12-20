"""Campaign simulation without the game: a fast strategic model of a mod's
campaign, for comparing starts and balance changes. See docs/CAMPAIGN_SIM.md
for what it models and what it leaves out."""
from .config import SimConfig
from .engine import Simulation, run_batch, simulate
from .world import World, build_world

__all__ = ["SimConfig", "Simulation", "World", "build_world", "simulate", "run_batch"]
