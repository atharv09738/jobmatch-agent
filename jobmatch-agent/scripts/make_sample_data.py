"""Generate the shared 60-posting sample dataset (Kaggle LinkedIn schema).

The sample keeps the project runnable with zero downloads: 60 hand-crafted
postings covering 5 role families x 3 cities x 3 seniority levels, with
skills lists, work types and a few salary mentions. The search project can
train/prepare the same file (its prepare step accepts --input).

Run: python scripts/make_sample_data.py [--rows N] [--out data/postings.csv]
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


CITIES = [
    ("Bengaluru, Karnataka, India", "Bangalore"),
    ("Gurugram, Haryana, India", "Gurgaon"),
    ("Pune, Maharashtra, India", "Pune"),
    ("Remote, India", "Remote"),
    ("Hyderabad, Telangana, India", "Hyderabad"),
]

ROLE_TEMPLATES = [
    # (title patterns, core skills, extra skills, desc fragments)
    ("software engineer", ["Python", "AWS", "Docker"],
     ["Kubernetes", "PostgreSQL", "React", "FastAPI"],
     "Build backend services for our marketplace. We use Python and AWS, "
     "ship weekly, and own services end to end. 3+ years experience."),
    ("data scientist", ["Python", "SQL", "machine learning"],
     ["PyTorch", "A/B testing", "Tableau", "statistics"],
     "Own models end-to-end: framing, training, and shipping with the product "
     "team. Strong SQL and Python required; experimentation experience a plus."),
    ("data engineer", ["SQL", "Spark", "Airflow"],
     ["dbt", "Kafka", "Snowflake", "Python"],
     "Build and run our data pipelines. Spark and Airflow daily; dbt and "
     "Snowflake nice to have. On-call rotation every 6 weeks."),
    ("product manager", ["roadmapping", "analytics", "SQL"],
     ["Figma", "A/B testing", "stakeholder management"],
     "Own the jobs-matching surface. Talk to users weekly, write specs, and "
     "work with design and engineering. Analytical mindset required."),
    ("frontend engineer", ["React", "TypeScript", "CSS"],
     ["Next.js", "testing", "accessibility", "Figma"],
     "Craft the chat interface. React + TypeScript stack, design-system work, "
     "and a strong bias for accessible UI."),
]

SENIORITY = [
    ("junior", ["entry level", "junior", "associate"]),
    ("mid", ["mid-level", "II"]),
    ("senior", ["senior", "III", "lead"]),
]

COMPANIES = [
    "Elip Technologies", "Nimbus Labs", "Kettle & Co", "Brightpay",
    "Foxtrot Analytics", "Sable Systems", "Marble Cloud", "Orbit Retail",
    "Pinewood Health", "Quartz AI", "Delta Logistics", "Verdant Foods",
    "Lantern Robotics", "Harbor Fintech", "Solstice Media", "Copper Junction",
]

SALARY_SNIPPETS = [
    "Salary $95k-$130k.", "Compensation $80,000-$110,000 per year.",
    "Pay: $120k to $150k annually.", "", "", "",
]


def make_rows(n: int = 60) -> list[dict]:
    rng = random.Random(42)
    rows = []
    for i in range(1, n + 1):
        role_tpl = ROLE_TEMPLATES[i % len(ROLE_TEMPLATES)]
        role = role_tpl[0]
        city, _ = CITIES[(i // 5) % len(CITIES)]
        comp = COMPANIES[(i * 7) % len(COMPANIES)]
        lvl_name, lvl_titles = SENIORITY[i % len(SENIORITY)]
        title_word = lvl_titles[(i // 3) % len(lvl_titles)]
        title = f"{title_word.capitalize()} {role}"
        core = role_tpl[1][:2] + [role_tpl[1][i % len(role_tpl[1])]]
        extra = [s for s in role_tpl[2] if rng.random() < 0.5][:3]
        skills = ", ".join(dict.fromkeys(core + extra))
        desc = role_tpl[3] + " " + rng.choice(SALARY_SNIPPETS)
        rows.append({
            "job_id": 880000 + i,
            "title": title,
            "company_name": comp,
            "location": city,
            "description": desc,
            "skills_desc": skills,
            "formatted_work_type": "Full-time" if i % 6 else "Contract",
            "formatted_experience_level": lvl_name.capitalize() + " ("
                                          + {"junior": "1-2", "mid": "3-5",
                                             "senior": "5+"}[lvl_name] + " yrs)",
        })
    return rows


FIELDS = ["job_id", "title", "company_name", "location", "description",
          "skills_desc", "formatted_work_type", "formatted_experience_level"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=60)
    ap.add_argument("--out", default=str(ROOT / "data" / "postings.csv"))
    args = ap.parse_args()

    rows = make_rows(args.rows)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} postings -> {out}")


if __name__ == "__main__":
    main()
