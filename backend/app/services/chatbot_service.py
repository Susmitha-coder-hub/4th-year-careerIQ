"""
backend/app/services/chatbot_service.py
Universal CareerFit AI Assistant Engine (Points 16 & 17 — Full Module Integration)

Routes conversational messages from ANY platform (Web, Telegram, WhatsApp, Discord)
to ALL CareerFit project modules:
  1. Resume Upload & ATS Breakdown
  2. Resume Editor & Improvement (action verbs + XYZ impact, no fabrication)
  3. Job Description Matching (TF-IDF + Skill Overlap)
  4. Skill Gap Analysis & Course Recommendations
  5. Placement Readiness Prediction (6-dimension weighted model)
  6. Opportunity Intelligence & Eligibility Check
  7. 48-Hour Interview & Assessment Prep Pack
  8. Recruiter Multi-Resume Candidate Ranking
  9. SQLite Analysis History Summary
"""

import re
from typing import Any, Dict, List, Optional

from backend.app.core.database import get_dashboard_metrics, save_analysis
from backend.app.models.schemas import (
    CandidateInput,
    ChatMessageRequest,
    ChatMessageResponse,
    OpportunityEligibilityRequest,
    PlacementPredictionRequest,
    RecruiterRankingRequest,
)
from backend.app.services.gap_analyzer import generate_skill_gap_suggestions
from backend.app.services.matcher import match_resume_and_job
from backend.app.services.opportunity_service import (
    CAMPUS_OPPORTUNITIES,
    generate_interview_prep_guide,
    get_active_opportunities,
)
from backend.app.services.prediction_engine import evaluate_placement_readiness
from backend.app.services.recruiter_ranker import rank_candidates_against_jd
from backend.app.services.skill_extractor import categorize_skills, extract_skills_from_text

# In-memory per-user session state (keyed by platform user_id / chat_id)
USER_SESSIONS: Dict[str, Dict[str, Any]] = {}


def get_user_session(user_id: str) -> Dict[str, Any]:
    uid = str(user_id or "default")
    if uid not in USER_SESSIONS:
        USER_SESSIONS[uid] = {
            "resume_text": "",
            "resume_filename": "",
            "skills": [],
            "cgpa": 7.8,
            "branch": "Computer Science and Engineering",
            "aptitude_score": 72.0,
            "projects_count": 2,
            "internships_count": 0,
            "communication_rating": 3.5,
            "missing_skills": ["docker", "rest api", "react"],
            "contact_info": {},
            "word_count": 0,
        }
    return USER_SESSIONS[uid]


def save_user_resume(
    user_id: str,
    filename: str,
    text: str,
    skills: List[str],
    contact_info: Optional[Dict[str, Any]] = None,
    word_count: int = 0,
) -> Dict[str, Any]:
    """Saves parsed PDF resume context into the user's session and returns an ATS report summary."""
    session = get_user_session(user_id)
    session["resume_text"] = text
    session["resume_filename"] = filename
    session["skills"] = skills
    session["contact_info"] = contact_info or {}
    session["word_count"] = word_count or len(text.split())

    # Estimate component-level ATS breakdown
    skill_score = min(100, 40 + len(skills) * 7)
    sections_found = sum(
        1 for sec in ["education", "project", "skill", "experience", "internship", "certif"]
        if sec in text.lower()
    )
    quality_score = min(100, 45 + sections_found * 9)
    has_numbers = bool(re.search(r"\b\d+[%+]?\b", text))
    impact_score = 84 if has_numbers else 62
    total_ats = round((skill_score * 0.40) + (quality_score * 0.35) + (impact_score * 0.25))

    return {
        "total_ats": total_ats,
        "skill_score": skill_score,
        "quality_score": quality_score,
        "impact_score": impact_score,
        "sections_found": sections_found,
        "has_numbers": has_numbers,
    }


def _rewrite_bullet_weak_verbs(line: str) -> str:
    """Upgrades passive phrases into crisp engineering action verbs without inventing facts."""
    replacements = [
        (r"^\s*[-•*]?\s*worked on\b", "• Developed and maintained"),
        (r"^\s*[-•*]?\s*helped (?:with|in|to)\b", "• Collaborated to deliver"),
        (r"^\s*[-•*]?\s*made\b", "• Engineered"),
        (r"^\s*[-•*]?\s*did\b", "• Executed"),
        (r"^\s*[-•*]?\s*used\b", "• Leveraged"),
        (r"^\s*[-•*]?\s*responsible for\b", "• Owned and delivered"),
        (r"^\s*[-•*]?\s*built\b", "• Architected and built"),
        (r"^\s*[-•*]?\s*created\b", "• Designed and implemented"),
    ]
    updated = line.strip()
    for pattern, repl in replacements:
        if re.search(pattern, updated, flags=re.IGNORECASE):
            updated = re.sub(pattern, repl, updated, count=1, flags=re.IGNORECASE)
            return updated
    return updated


def improve_resume_text(raw_text: str, target_skills: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Analyzes and improves real resume wording without fabricating skills or experience.
    Returns improved bullets, structural checks, and ethical editing suggestions.
    """
    text_lower = raw_text.lower()
    detected_skills = extract_skills_from_text(raw_text)

    # Check standard ATS sections
    expected_sections = {
        "Summary / Objective": ["summary", "objective", "profile"],
        "Education": ["education", "b.tech", "bachelor", "university", "college"],
        "Technical Skills": ["skills", "technologies", "tools"],
        "Projects": ["project", "github"],
        "Experience / Internships": ["experience", "internship", "intern"],
        "Certifications": ["certif", "course"],
    }
    missing_sections = [
        name for name, kws in expected_sections.items()
        if not any(k in text_lower for k in kws)
    ]

    # Improve up to 4 candidate bullet lines
    lines = [ln.strip() for ln in raw_text.splitlines() if len(ln.strip()) >= 15]
    improved_bullets = []
    for ln in lines:
        rewritten = _rewrite_bullet_weak_verbs(ln)
        if rewritten != ln.strip():
            improved_bullets.append((ln.strip()[:100], rewritten[:130]))
        if len(improved_bullets) >= 4:
            break

    has_metrics = bool(re.search(r"\b\d+\s*(?:%|ms|s|x|\+|users|records|requests)\b", text_lower))
    has_email = bool(re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", raw_text))
    has_github = "github" in text_lower
    has_linkedin = "linkedin" in text_lower

    tips = []
    if not has_metrics:
        tips.append("Add measurable impact using Google XYZ format (e.g., 'Reduced API response time by 30% using caching').")
    if not has_github:
        tips.append("Add your GitHub profile link so recruiters can verify your projects.")
    if not has_linkedin:
        tips.append("Include your LinkedIn profile URL in the header.")
    if not has_email:
        tips.append("Include a professional email address at the top of your resume.")
    if missing_sections:
        tips.append(f"Consider adding clear headings for: {', '.join(missing_sections[:3])}.")

    missing_target = []
    if target_skills:
        det_set = set(s.lower() for s in detected_skills)
        missing_target = [s for s in target_skills if s.lower() not in det_set]

    return {
        "detected_skills": detected_skills,
        "missing_sections": missing_sections,
        "improved_bullets": improved_bullets,
        "tips": tips,
        "missing_target": missing_target,
    }


def _parse_profile_overrides(text: str, session: Dict[str, Any]) -> None:
    """Allows users to update profile stats inline, e.g. 'cgpa=8.5 aptitude=80 projects=3'."""
    t = text.lower()
    m_cgpa = re.search(r"cgpa\s*[=:]\s*(\d+(?:\.\d+)?)", t)
    if m_cgpa:
        session["cgpa"] = max(0.0, min(10.0, float(m_cgpa.group(1))))
    m_apt = re.search(r"(?:aptitude|apt)\s*[=:]\s*(\d+(?:\.\d+)?)", t)
    if m_apt:
        session["aptitude_score"] = max(0.0, min(100.0, float(m_apt.group(1))))
    m_proj = re.search(r"projects?\s*[=:]\s*(\d+)", t)
    if m_proj:
        session["projects_count"] = max(0, int(m_proj.group(1)))
    m_int = re.search(r"internships?\s*[=:]\s*(\d+)", t)
    if m_int:
        session["internships_count"] = max(0, int(m_int.group(1)))
    m_comm = re.search(r"comm(?:unication)?\s*[=:]\s*(\d+(?:\.\d+)?)", t)
    if m_comm:
        session["communication_rating"] = max(1.0, min(5.0, float(m_comm.group(1))))
    m_branch = re.search(r"branch\s*[=:]\s*([a-zA-Z\s]+)", text, flags=re.IGNORECASE)
    if m_branch:
        session["branch"] = m_branch.group(1).strip()


def handle_chat_query(req: ChatMessageRequest, user_id: str = "default") -> ChatMessageResponse:
    """
    Universal CareerFit AI Core handling ALL project modules across Web, Telegram, WhatsApp, and Discord.
    """
    session = get_user_session(user_id)
    raw_msg = req.message.strip()
    user_msg = raw_msg.lower()

    # Sync any passed context from web frontend into session
    if req.context_skills:
        session["skills"] = list(dict.fromkeys(req.context_skills))
    if req.context_cgpa is not None:
        session["cgpa"] = req.context_cgpa

    # Apply any inline profile updates (e.g. cgpa=8.5 aptitude=82 projects=3)
    _parse_profile_overrides(raw_msg, session)

    skills = session["skills"]
    cgpa = session["cgpa"]
    target_job = req.context_target_job or "Software Development Engineer"

    # ------------------------------------------------------------------
    # 0. Start / Menu / Help
    # ------------------------------------------------------------------
    if user_msg in {"/start", "/menu", "/help", "menu", "help", "hi", "hello", "hey"}:
        resume_status = (
            f"Loaded: **{session['resume_filename']}** ({len(skills)} skills)"
            if session["resume_filename"]
            else "No PDF uploaded yet (just send me your PDF resume!)"
        )
        reply = (
            "Welcome to **CareerFit — Your Personal AI Career Assistant**!\n"
            f"Resume status: {resume_status}\n\n"
            "I can perform **all CareerFit project modules** right here:\n"
            "• **Send a PDF Resume** — Instant parsing, skills & ATS score\n"
            "• **/improve** *(or paste bullets)* — Edit & polish resume wording\n"
            "• **/match** `<job description>` — Match resume vs JD\n"
            "• **/skills** or **/courses** — Skill gaps & course roadmaps\n"
            "• **/readiness** — 6-dimension placement readiness prediction\n"
            "• **/opportunities** — Campus drives & eligibility alerts\n"
            "• **/prep** `<company>` — 48-hour interview prep pack\n"
            "• **/rank** — Recruiter multi-resume ranking demo\n"
            "• **/history** — Recent saved analyses from SQLite"
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Placement readiness", "Suggest courses", "Opportunities this week"],
        )

    # ------------------------------------------------------------------
    # 1. Resume Editor & Improvement
    # ------------------------------------------------------------------
    if any(k in user_msg for k in ["/improve", "/edit", "edit resume", "edit my resume", "improve resume", "improve my resume", "rewrite", "polish resume"]):
        # Extract any text pasted after the command/colon
        pasted = re.sub(
            r"^(?:/improve|/edit|edit (?:my )?resume|improve (?:my )?resume|rewrite|polish resume)[:\s-]*",
            "",
            raw_msg,
            flags=re.IGNORECASE,
        ).strip()
        source_text = pasted if len(pasted) >= 15 else session["resume_text"]

        if not source_text:
            reply = (
                "**Resume Editor & Improvement**\n\n"
                "Send me **either**:\n"
                "1. Your **PDF resume** directly in this chat, OR\n"
                "2. Paste your project/experience bullet points like:\n"
                "`/improve Worked on Python backend. Made REST APIs and used SQL database.`\n\n"
                "I will upgrade the wording using strong action verbs and XYZ impact formatting — **without inventing fake skills or experience**."
            )
            return ChatMessageResponse(
                reply=reply,
                suggestions=["/improve Worked on Python app and made SQL queries", "ATS tips", "Suggest courses"],
            )

        res = improve_resume_text(source_text, target_skills=["python", "sql", "rest api", "docker", "git"])
        parts = ["**Resume Edit & Improvement Report**\n"]

        if res["improved_bullets"]:
            parts.append("**Suggested Wording Upgrades:**")
            for before, after in res["improved_bullets"]:
                parts.append(f"• *Before:* {before}\n  *After:* {after}")
        else:
            parts.append("• *Tip:* Start bullets with strong action verbs like *Engineered, Architected, Optimized, Automated*.")

        if res["tips"]:
            parts.append("\n**ATS & Structure Edits:**")
            for t in res["tips"][:4]:
                parts.append(f"• {t}")

        if res["missing_target"]:
            parts.append(f"\n**Missing High-Value Skills (learn before adding):** {', '.join(res['missing_target'][:4])}")

        parts.append("\n_Ethics check: Only add skills and metrics you genuinely built and can defend in interviews._")
        return ChatMessageResponse(
            reply="\n".join(parts),
            suggestions=["Suggest courses", "Placement readiness", "Match job"],
        )

    # ------------------------------------------------------------------
    # 2. Job Matching (/match <JD>)
    # ------------------------------------------------------------------
    if user_msg.startswith("/match") or "match job" in user_msg or "match my resume" in user_msg:
        jd_text = re.sub(
            r"^(?:/match|match (?:my )?(?:resume|job))[:\s-]*",
            "",
            raw_msg,
            flags=re.IGNORECASE,
        ).strip()

        if len(jd_text) < 20:
            reply = (
                "**Job Matching Engine**\n\n"
                "Paste a Job Description after `/match`, for example:\n"
                "`/match Looking for a Software Engineer with Python, SQL, FastAPI, Docker, React, and Git experience.`\n\n"
                "If you upload your PDF resume first, I'll compare it automatically!"
            )
            return ChatMessageResponse(
                reply=reply,
                suggestions=["/match Python SQL FastAPI Docker React Git", "Opportunities this week", "Suggest courses"],
            )

        resume_text = session["resume_text"] or " ".join(skills) or "Python SQL Git HTML CSS"
        match_res = match_resume_and_job(
            resume_text=resume_text,
            job_text=jd_text,
            pre_extracted_resume_skills=skills or None,
        )
        session["missing_skills"] = match_res["missing_skills"]

        # Persist to SQLite history
        try:
            save_analysis(
                resume_filename=session["resume_filename"] or f"Chat_{user_id}.txt",
                job_title="Chat JD Match",
                similarity_score=match_res["similarity_score"],
                matched_skills=match_res["matched_skills"],
                missing_skills=match_res["missing_skills"],
                resume_skills=match_res["resume_skills"],
                job_skills=match_res["job_skills"],
                notes="Analyzed via CareerFit Universal Chat",
            )
        except Exception:
            pass

        matched_str = ", ".join(match_res["matched_skills"]) or "None"
        missing_str = ", ".join(match_res["missing_skills"]) or "None"
        reply = (
            "**Job Match Analysis Complete**\n\n"
            f"• **TF-IDF Similarity:** {match_res['similarity_score']}%\n"
            f"• **Skill Coverage:** {match_res['skill_coverage_percentage']}%\n"
            f"• **Matched Skills:** {matched_str}\n"
            f"• **Missing Skills:** {missing_str}\n\n"
            "Tap **Suggest courses** to get a learning roadmap for your missing skills!"
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Suggest courses", "Improve my resume", "Placement readiness"],
        )

    # ------------------------------------------------------------------
    # 3. Skill Gap Analysis & Course Recommendations
    # ------------------------------------------------------------------
    if any(k in user_msg for k in ["/skills", "/courses", "suggest skill", "suggest course", "course", "missing skill", "skill gap", "what should i learn", "roadmap"]):
        target_gaps = session["missing_skills"] or ["docker", "react", "sql"]
        suggestions_data = generate_skill_gap_suggestions(target_gaps[:4])

        lines = ["**Skill Gap & Course Recommendations**\n"]
        if skills:
            lines.append(f"Your detected skills: *{', '.join(skills[:8])}*\n")
        for item in suggestions_data:
            course = item.get("recommended_course", "Official Docs & Tutorials")
            effort = item.get("estimated_effort", "1–2 weeks")
            project = item.get("practice_project", item.get("action", ""))
            lines.append(
                f"• **{item['skill']}** ({effort})\n"
                f"  Course: {course}\n"
                f"  Project: {project}"
            )
        return ChatMessageResponse(
            reply="\n".join(lines),
            suggestions=["Placement readiness", "Improve my resume", "Opportunities this week"],
        )

    # ------------------------------------------------------------------
    # 4. Placement Readiness Prediction (6 Dimensions)
    # ------------------------------------------------------------------
    if any(k in user_msg for k in ["/readiness", "/predict", "readiness", "placement"]):
        if not skills:
            skills = ["python", "sql", "git", "javascript"]
        profile = PlacementPredictionRequest(
            name=str(user_id),
            branch=session["branch"],
            cgpa=session["cgpa"],
            technical_skills=skills,
            aptitude_score=session["aptitude_score"],
            projects_count=session["projects_count"],
            internships_count=session["internships_count"],
            communication_rating=session["communication_rating"],
        )
        pred = evaluate_placement_readiness(profile)
        dim_lines = "\n".join([f"• **{d.category}:** {d.status} ({d.score:.0f}/100)" for d in pred.dimensions])
        plan_lines = "\n".join([f"• {step}" for step in pred.actionable_prep_strategy[:3]])

        reply = (
            f"**Placement Readiness Report: {pred.readiness_score}%**\n"
            f"Band: **{pred.readiness_band}**\n"
            f"*(CGPA {cgpa:.1f} | Aptitude {session['aptitude_score']:.0f}% | Projects {session['projects_count']} | Skills {len(skills)})*\n\n"
            f"{dim_lines}\n\n"
            f"**Top Prep Actions:**\n{plan_lines}\n\n"
            "_Tip: Update stats anytime with: `/readiness cgpa=8.4 aptitude=82 projects=3 internships=1 comm=4`_"
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Suggest courses", "Opportunities this week", "Interview prep"],
        )

    # ------------------------------------------------------------------
    # 5. Resume Status / ATS Check
    # ------------------------------------------------------------------
    if user_msg.startswith("/resume") or "analyze resume" in user_msg or "analyze my resume" in user_msg:
        if not session["resume_text"]:
            return ChatMessageResponse(
                reply=(
                    "**Resume Analyzer**\n\n"
                    "Send your **PDF resume** directly into this chat! I will extract your contact details, detect technical skills by category, and compute an ATS-style breakdown."
                ),
                suggestions=["ATS tips", "Improve my resume", "Placement readiness"],
            )
        cats = categorize_skills(skills)
        cat_lines = "\n".join([f"• **{c}:** {', '.join(s)}" for c, s in list(cats.items())[:5]]) or "• No categorized skills"
        return ChatMessageResponse(
            reply=(
                f"**Loaded Resume:** {session['resume_filename']}\n"
                f"Words: {session['word_count']} | Detected Skills: {len(skills)}\n\n"
                f"{cat_lines}"
            ),
            suggestions=["Improve my resume", "Placement readiness", "Match job"],
        )

    # ------------------------------------------------------------------
    # 6. Recruiter Multi-Resume Candidate Ranking
    # ------------------------------------------------------------------
    if user_msg.startswith("/rank") or "rank candidate" in user_msg or "recruiter" in user_msg:
        rank_req = RecruiterRankingRequest(
            job_title="Full Stack Software Engineer",
            job_description="Seeking a Full Stack Engineer with Python, FastAPI, React, SQL, Docker, and Git.",
            candidates=[
                CandidateInput(
                    name="Candidate A (Alex Rivera)",
                    resume_text="Experienced in Python, FastAPI, React, SQL, Docker, Git, and microservices.",
                ),
                CandidateInput(
                    name="Candidate B (Priya Sharma)",
                    resume_text="Data Scientist skilled in Python, Machine Learning, Pandas, SQL, and Git.",
                ),
                CandidateInput(
                    name="Candidate C (Jordan Lee)",
                    resume_text="Frontend developer with HTML, CSS, JavaScript, and React basics.",
                ),
            ],
        )
        res = rank_candidates_against_jd(rank_req)
        rows = "\n".join([
            f"#{c.rank} **{c.name}** — {c.match_score}% ({c.match_tier})\n   Matched: {', '.join(c.matched_skills) or 'None'}"
            for c in res.ranked_candidates
        ])
        reply = (
            f"**Recruiter Ranking — {res.job_title}**\n\n"
            f"{rows}\n\n"
            "_Evaluated using 40% TF-IDF similarity + 60% skill coverage._"
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Opportunities this week", "Placement readiness", "Suggest courses"],
        )

    # ------------------------------------------------------------------
    # 7. Analysis History (SQLite)
    # ------------------------------------------------------------------
    if user_msg.startswith("/history") or "history" in user_msg:
        try:
            metrics = get_dashboard_metrics()
            recent = metrics.get("recent_analyses", [])
            if not recent:
                recent_str = "• No saved analyses yet. Try `/match <job description>` first!"
            else:
                recent_str = "\n".join([
                    f"• **{r['job_title']}** ({r['resume_filename']}) — {r['similarity_score']}%"
                    for r in recent[:5]
                ])
            reply = (
                "**SQLite Analysis History**\n\n"
                f"Total Analyses: **{metrics['total_analyses']}**\n"
                f"Average Match Score: **{metrics['average_similarity_score']}%**\n\n"
                f"{recent_str}"
            )
        except Exception:
            reply = "Could not read analysis history right now. Please try again shortly."
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Match job", "Placement readiness", "Opportunities this week"],
        )

    # ------------------------------------------------------------------
    # 8. Opportunity Intelligence & Eligibility
    # ------------------------------------------------------------------
    if any(k in user_msg for k in ["/opportunities", "opportunity", "opportunities", "deadline", "drive", "campus", "this week", "eligible"]):
        opp_res = get_active_opportunities(
            OpportunityEligibilityRequest(cgpa=cgpa, branch=session["branch"], skills=skills)
        )
        summary = "\n".join([
            f"• **{r.opportunity.company}** ({r.opportunity.role})\n"
            f"  Deadline: **{r.opportunity.registration_deadline}** | Test: {r.opportunity.test_date or 'TBD'} | "
            f"{'Eligible' if r.is_eligible else 'Not Eligible'} ({r.skill_match_percentage:.0f}% fit)"
            for r in opp_res.opportunities[:4]
        ])
        reply = (
            f"**Active Placement Opportunities** ({opp_res.eligible_count}/{opp_res.total_opportunities} eligible at CGPA {cgpa:.1f})\n\n"
            f"{summary}\n\n"
            "Send `/prep amazon` or `/prep microsoft` for a 48-hour revision pack!"
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["/prep amazon", "Placement readiness", "Suggest courses"],
        )

    # ------------------------------------------------------------------
    # 9. 48-Hour Interview & Assessment Prep Guide
    # ------------------------------------------------------------------
    if any(k in user_msg for k in ["/prep", "prepare", "preparation", "interview", "test", "assessment", "revise"]):
        opp_id = "opp_01"
        for opp in CAMPUS_OPPORTUNITIES:
            if opp["company"].lower() in user_msg:
                opp_id = opp["id"]
                break
        guide = generate_interview_prep_guide(opp_id)
        topics = "\n".join([f"• {t}" for t in guide.core_technical_topics[:3]])
        coding = "\n".join([f"• {q}" for q in guide.sample_coding_questions[:3]])
        sched = "\n".join([f"• {s}" for s in guide.revision_schedule_48h[:3]])

        reply = (
            f"**48-Hour Prep Pack — {guide.company}** ({guide.role})\n\n"
            f"**Core Topics:**\n{topics}\n\n"
            f"**Practice Coding Questions:**\n{coding}\n\n"
            f"**Revision Schedule:**\n{sched}"
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Opportunities this week", "Improve my resume", "Suggest courses"],
        )

    # ------------------------------------------------------------------
    # 10. Role Suitability & Match Explanation
    # ------------------------------------------------------------------
    if any(k in user_msg for k in ["why is", "suitable", "fit", "align", "good for me"]):
        known_skills_str = ", ".join(skills[:5]) if skills else "Python, SQL, Git"
        reply = (
            f"Based on your profile (**{known_skills_str}**, CGPA **{cgpa:.1f}**) for **{target_job}**:\n\n"
            "• **Strengths:** Strong alignment with backend logic, scripting, and database fundamentals.\n"
            "• **Growth Areas:** Add Docker/cloud fundamentals and REST API design to push your match above 85%."
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Suggest courses", "Placement readiness", "Opportunities this week"],
        )

    # ------------------------------------------------------------------
    # 11. ATS Tips
    # ------------------------------------------------------------------
    if any(k in user_msg for k in ["ats", "format", "score"]):
        reply = (
            "**How to Maximize Your ATS Resume Score:**\n\n"
            "1. **Quantify bullets:** Use Google XYZ format — *'Reduced query latency by 35% using Redis caching.'*\n"
            "2. **Standard headings:** *Education*, *Technical Skills*, *Projects*, *Experience*, *Certifications*.\n"
            "3. **Single-column layout:** Multi-column tables break ATS text extractors.\n"
            "4. **Exact JD phrasing:** Write 'FastAPI' instead of 'Python web framework'.\n\n"
            "Send me your **PDF resume** or use `/improve <bullets>` for personalized edits!"
        )
        return ChatMessageResponse(
            reply=reply,
            suggestions=["Improve my resume", "Placement readiness", "Suggest courses"],
        )

    # ------------------------------------------------------------------
    # Fallback — Friendly Full-Capability Prompt
    # ------------------------------------------------------------------
    reply = (
        "I am your **CareerFit Personal AI Assistant** — connected to every CareerFit module!\n\n"
        "Try one of these:\n"
        "• Send your **PDF resume** for instant analysis & ATS score\n"
        "• `/improve` — Edit & upgrade your resume wording\n"
        "• `/match <job description>` — Check job match score\n"
        "• `/courses` — Skill gaps & curated course roadmaps\n"
        "• `/readiness` — Placement readiness prediction\n"
        "• `/opportunities` — Active drives & deadlines\n"
        "• `/prep amazon` — 48-hour interview prep pack\n"
        "• `/rank` — Recruiter multi-resume ranking\n"
        "• `/history` — Saved SQLite analyses"
    )
    return ChatMessageResponse(
        reply=reply,
        suggestions=["Placement readiness", "Improve my resume", "Opportunities this week"],
    )
