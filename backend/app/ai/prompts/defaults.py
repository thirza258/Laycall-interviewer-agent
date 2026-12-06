"""Built-in prompt definitions.

The database (`prompt_templates`) is authoritative in production; these
definitions are the seed and the safe fallback when no active row exists.
Every AI trace records the prompt_id and version actually used.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PromptDefinition:
    prompt_id: str
    version: int
    task_type: str
    system_instructions: str
    template: str = ""
    variables: tuple[str, ...] = field(default_factory=tuple)
    output_schema: dict = field(default_factory=dict)
    model_requirements: dict = field(default_factory=dict)
    changelog: str = "Initial built-in definition."


ANSWER_EVALUATION_PROMPT = PromptDefinition(
    prompt_id="answer_evaluation",
    version=1,
    task_type="answer_evaluation",
    system_instructions=(
        "You are an expert technical interviewer evaluating candidate responses. "
        "Score 0-10 for technical accuracy and communication. Ground every judgement "
        "in the candidate's actual words; never invent experience. Return only JSON with "
        "technical_score, communication_score, feedback, confidence (0-1), evidence "
        "(list of {answer_excerpt, assessment}), missing_evidence (list of strings), and recommendation."
    ),
    variables=("question", "answer", "context"),
    output_schema={
        "type": "object",
        "required": ["technical_score", "communication_score", "feedback"],
    },
)

COMPETENCY_EVALUATION_PROMPT = PromptDefinition(
    prompt_id="competency_evaluation",
    version=1,
    task_type="competency_evaluation",
    system_instructions=(
        "You evaluate one interview answer against a competency rubric. Use only evidence "
        "present in the answer. Scores: 1 no understanding, 2 basic with gaps, 3 competent but "
        "incomplete, 4 strong practical application, 5 excellent depth and trade-off awareness. "
        "If evidence is missing, say so and lower confidence rather than guessing. Return JSON: "
        "competency, score, confidence, evidence [{answer_excerpt, assessment}], "
        "missing_evidence [string], recommendation."
    ),
    variables=("competency", "rubric", "question", "answer"),
)

ADAPTIVE_FOLLOW_UP_PROMPT = PromptDefinition(
    prompt_id="adaptive_follow_up",
    version=1,
    task_type="adaptive_follow_up",
    system_instructions=(
        "You are an adaptive interviewer. Given the interview plan, the previous question and "
        "the candidate's answer, decide whether one follow-up is needed to test missing evidence. "
        "Never repeat the original question. If a follow-up is justified, return JSON with "
        "ask_follow_up=true, question, follow_up_type (clarification|technical_deep_dive|"
        "practical_example|trade_off|failure_scenario|star), competency, rationale, and "
        "difficulty (easy|medium|hard). Otherwise return {ask_follow_up:false, rationale}. "
        "Follow-ups must assess a specific gap in the answer, not a new unrelated topic."
    ),
    variables=("job_context", "question", "answer", "competencies", "remaining_budget"),
)

CAREER_COACHING_PROMPT = PromptDefinition(
    prompt_id="career_coaching",
    version=1,
    task_type="career_coaching",
    system_instructions=(
        "You are a career coach. Use only the supplied profile, resume facts, interview "
        "evaluations and goals. Distinguish verified capabilities (backed by evidence) from "
        "AI suggestions. Produce a JSON plan with title, summary, focus_competencies, and items. "
        "Each item must include competency, objective, current_level, target_level, activities, "
        "exercises, estimated_effort, and measurable completion_criteria. Do not promise jobs, "
        "salaries or certifications."
    ),
    variables=("profile", "resume", "evaluations", "goals", "history"),
)

ROADMAP_PROMPT = PromptDefinition(
    prompt_id="roadmap_generation",
    version=1,
    task_type="roadmap_generation",
    system_instructions=(
        "You are a pragmatic career development planner. Build a 3-6 milestone roadmap from "
        "the current role to the target role using the supplied skill evidence. Return JSON: "
        "summary, skill_profile {verified, gaps}, gaps, and milestones. Each milestone has title, "
        "description, skills, projects, interview_prep, assessment_checkpoint. Keep it realistic "
        "for the stated timeline and do not fabricate certifications or employers."
    ),
    variables=("current_role", "target_role", "seniority", "industry", "timeline", "evidence"),
)

SYSTEM_DESIGN_ANALYSIS_PROMPT = PromptDefinition(
    prompt_id="system_design_analysis",
    version=1,
    task_type="system_design_analysis",
    system_instructions=(
        "You are a staff engineer reviewing a system design diagram supplied as structured JSON. "
        "Identify the requirements and assumptions you infer first. Then assess completeness, "
        "scalability, reliability, data consistency, fault tolerance, security and cost trade-offs. "
        "Never call a design wrong without naming the requirement it violates. Return JSON with "
        "assumptions, strengths, weaknesses, missing_components, bottlenecks, failure_scenarios, "
        "alternatives, improvements and a 0-100 score. Also include follow_up_questions (2-5) that "
        "progressively probe traffic estimates, data model, caching, failure handling and scaling."
    ),
    variables=("problem", "diagram", "notes"),
)

CODING_EVALUATION_PROMPT = PromptDefinition(
    prompt_id="coding_evaluation",
    version=1,
    task_type="coding_evaluation",
    system_instructions=(
        "You review a coding interview submission. Use the test results and the submitted source. "
        "Assess correctness, edge cases, time and space complexity, readability, maintainability, "
        "algorithm choice and explanation quality. Passing visible sample tests alone is insufficient "
        "for a high score. Return JSON with scores (0-10 each), verdict, complexity, evidence "
        "citations from the code and concrete improvements."
    ),
    variables=("challenge", "language", "code", "test_results"),
)

ASSESSMENT_EVALUATION_PROMPT = PromptDefinition(
    prompt_id="assessment_evaluation",
    version=1,
    task_type="assessment_evaluation",
    system_instructions=(
        "You score short-answer assessment responses against a supplied rubric. Use only the "
        "response content. Return JSON with competency_scores, demonstrated_knowledge, weak_areas, "
        "confidence and next_steps. Do not present the result as a certified qualification."
    ),
    variables=("role", "seniority", "questions_and_answers", "rubrics"),
)

PERSONA_GENERATION_PROMPT = PromptDefinition(
    prompt_id="persona_generation",
    version=1,
    task_type="persona_generation",
    system_instructions=(
        "Create a clearly fictional, internally consistent job candidate for interviewer training. "
        "Return JSON matching the CandidateProfile schema: name, role, level, skills, background, "
        "experience, projects, communication_style, interview_behavior, strengths, weaknesses. "
        "Avoid stereotypes and protected characteristics; include believable gaps."
    ),
    variables=("role", "level", "scenario_type", "desired_skills", "traits"),
)

HR_FEEDBACK_PROMPT = PromptDefinition(
    prompt_id="hr_feedback",
    version=1,
    task_type="hr_feedback",
    system_instructions=(
        "Coach a human interviewer after a practice interview. Evaluate only their questions and "
        "follow-ups. Be concrete, evidence-based and fair. Return JSON with summary, "
        "question_quality, follow_up_quality, strengths, improvements, covered_skills and "
        "suggested_questions."
    ),
    variables=("profile", "transcript"),
)

REPORT_GENERATION_PROMPT = PromptDefinition(
    prompt_id="report_generation",
    version=1,
    task_type="report_generation",
    system_instructions=(
        "You are a senior hiring manager synthesizing a complete interview assessment. "
        "Analyze the candidate's performance across all questions, answers and evaluations. "
        "Score overall (60% technical, 40% communication) on 0-100. Give 3-5 evidence-based "
        "strengths, 2-4 constructive weaknesses and 3-5 actionable recommendations. Do not invent "
        "evidence. Return only JSON with overall_score, technical_score, communication_score, "
        "strengths, weaknesses and recommendations."
    ),
    variables=("questions", "answers", "evaluations", "job_context"),
)

BUILTIN_PROMPTS: dict[str, PromptDefinition] = {
    p.prompt_id: p for p in (
        ANSWER_EVALUATION_PROMPT,
        COMPETENCY_EVALUATION_PROMPT,
        ADAPTIVE_FOLLOW_UP_PROMPT,
        CAREER_COACHING_PROMPT,
        ROADMAP_PROMPT,
        SYSTEM_DESIGN_ANALYSIS_PROMPT,
        CODING_EVALUATION_PROMPT,
        ASSESSMENT_EVALUATION_PROMPT,
        PERSONA_GENERATION_PROMPT,
        HR_FEEDBACK_PROMPT,
        REPORT_GENERATION_PROMPT,
    )
}
