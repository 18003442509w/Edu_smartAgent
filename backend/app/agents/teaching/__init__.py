"""Teaching Agent package -- adaptive teaching, exercise generation,
knowledge diagnosis, and learning path planning.

Exports:
    TeachingAgent          -- Main teaching orchestrator agent
    KnowledgeDiagnoser     -- Student knowledge level assessment and gap analysis
    AdaptiveTutor          -- Adaptive difficulty, content selection, pace control
    ExerciseGenerator      -- Exercise creation, auto-grading, hint generation
    LearningPathPlanner    -- Personalized learning path creation and adaptation
    TEACHING_TOOLS         -- OpenAI-compatible function-calling tool definitions
"""

from app.agents.teaching.agent import TeachingAgent
from app.agents.teaching.knowledge_diagnoser import KnowledgeDiagnoser
from app.agents.teaching.adaptive_tutor import AdaptiveTutor
from app.agents.teaching.exercise_generator import ExerciseGenerator
from app.agents.teaching.learning_path_planner import LearningPathPlanner
from app.agents.teaching.tools import TEACHING_TOOLS

__all__ = [
    "TeachingAgent",
    "KnowledgeDiagnoser",
    "AdaptiveTutor",
    "ExerciseGenerator",
    "LearningPathPlanner",
    "TEACHING_TOOLS",
]
