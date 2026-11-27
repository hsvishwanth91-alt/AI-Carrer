"""Single source of truth for platform modules."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ModuleInfo:
    key: str
    label: str
    stage: int
    implemented: bool = False


MODULES: tuple[ModuleInfo, ...] = (
    ModuleInfo("resume", "Resume Intelligence", 2, True),
    ModuleInfo("internship", "Internship Intelligence", 2, True),
    ModuleInfo("skills", "Skill Verification", 2, True),
    ModuleInfo("gap", "Career Gap Intelligence", 2, True),
    ModuleInfo("scam", "Job Scam Detector", 3, True),
    ModuleInfo("github", "GitHub Analyzer", 3, True),
    ModuleInfo("linkedin", "LinkedIn Analyzer", 3, True),
    ModuleInfo("interview", "Adaptive Interviewer", 4, True),
    ModuleInfo("readiness", "Readiness Simulator", 4, True),
    ModuleInfo("roadmap", "Career Roadmap", 4, True),
    ModuleInfo("twin", "AI Career Twin", 5, True),
)
MODULE_KEYS = frozenset(m.key for m in MODULES)
