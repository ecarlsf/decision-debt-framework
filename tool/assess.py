#!/usr/bin/env python3
"""Interactive Decision Debt assessment tool.

Walks through a structured diagnostic to identify and score decision debt
in a product or project. Can also use an LLM to generate specific
recommendations based on your answers.

Usage:
    python assess.py
    python assess.py --project "Our new AI-powered onboarding flow"
    python assess.py --with-ai  # Use Claude to generate personalized recommendations
"""

import argparse
import json
import os
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.prompt import IntPrompt, Prompt

console = Console()

CATEGORIES = {
    "user": {
        "name": "User Debt",
        "description": "Building without validated user need",
        "questions": [
            "Have you talked to real users about this specific problem in the last 2 weeks?",
            "Can you name 3 specific users who would use this feature on day 1?",
            "Do you have evidence (not intuition) that users want this?",
            "Is there a documented user problem statement that the team agrees on?",
        ],
    },
    "scope": {
        "name": "Scope Debt",
        "description": "Undefined boundaries that compound with AI speed",
        "questions": [
            "Is there a written definition of what's IN and OUT of scope?",
            "Has the team said 'no' to at least 3 things this sprint?",
            "Could a new engineer understand the boundaries without asking you?",
            "If an AI tool generated 5x more features, would you know which to keep?",
        ],
    },
    "priority": {
        "name": "Priority Debt",
        "description": "Everything feels buildable, so nothing gets ranked",
        "questions": [
            "Is there a single, unambiguous #1 priority this week?",
            "If forced to ship only one thing this month, does the team agree what it is?",
            "Are priorities based on impact estimates, or on who asked loudest?",
            "When a new idea comes up, is there a clear process for where it goes?",
        ],
    },
    "measurement": {
        "name": "Measurement Debt",
        "description": "No success criteria defined before building",
        "questions": [
            "Is there a specific metric that defines success for this work?",
            "Will you know within 1 week of launch whether it worked?",
            "Is there a pre-committed threshold below which you'd kill the feature?",
            "Does the team agree on what 'done' means (not just 'shipped')?",
        ],
    },
    "integration": {
        "name": "Integration Debt",
        "description": "Components built independently without system design",
        "questions": [
            "Is there a system architecture diagram that's current (updated in last 2 weeks)?",
            "Do the components being built have defined interfaces/contracts?",
            "Has anyone tested the end-to-end flow (not just individual pieces)?",
            "If two features shipped simultaneously, would they conflict?",
        ],
    },
}


def run_assessment(project_name: str | None = None) -> dict:
    """Run the interactive assessment and return scored results."""

    if project_name:
        console.print(Panel(project_name, title="Project Under Assessment", border_style="blue"))
    else:
        console.print(Panel("General Decision Debt Assessment", border_style="blue"))

    console.print(
        "\nFor each question, rate how true it is for your current project:\n"
        "  [bold]1[/bold] = Not at all  [bold]2[/bold] = Slightly  "
        "[bold]3[/bold] = Moderately  [bold]4[/bold] = Mostly  [bold]5[/bold] = Completely\n",
        style="dim",
    )

    results = {}

    for cat_key, cat in CATEGORIES.items():
        console.print(f"\n[bold]{cat['name']}[/bold] — {cat['description']}")
        console.print("─" * 60, style="dim")

        scores = []
        for q in cat["questions"]:
            score = IntPrompt.ask(f"  {q}", choices=["1", "2", "3", "4", "5"])
            scores.append(score)

        # Decision clarity is the average score (higher = less debt)
        clarity = sum(scores) / len(scores)
        # Debt score: invert clarity (low clarity = high debt)
        debt_score = round(6 - clarity, 1)  # Scale so 5 clarity → 1 debt, 1 clarity → 5 debt

        results[cat_key] = {
            "name": cat["name"],
            "scores": scores,
            "clarity": round(clarity, 1),
            "debt_score": debt_score,
        }

    return results


def display_results(results: dict, project_name: str | None = None):
    """Display the assessment results."""

    console.print("\n")
    console.print(Panel.fit("DECISION DEBT SCORECARD", style="bold red"))

    table = Table()
    table.add_column("Category", style="bold")
    table.add_column("Clarity", justify="center")
    table.add_column("Debt Level", justify="center")
    table.add_column("Status", justify="center")

    total_debt = 0
    for cat_key, r in results.items():
        total_debt += r["debt_score"]

        if r["debt_score"] <= 2:
            status = "[green]LOW[/green]"
        elif r["debt_score"] <= 3.5:
            status = "[yellow]MODERATE[/yellow]"
        else:
            status = "[red]HIGH[/red]"

        table.add_row(
            r["name"],
            f"{r['clarity']}/5",
            f"{r['debt_score']}/5",
            status,
        )

    console.print(table)

    avg_debt = round(total_debt / len(results), 1)
    console.print(f"\n[bold]Overall Decision Debt Score: {avg_debt}/5[/bold]")

    if avg_debt <= 2:
        console.print("[green]Low debt — you're deciding before building. Keep it up.[/green]")
    elif avg_debt <= 3.5:
        console.print(
            "[yellow]Moderate debt — slow down on execution, speed up on decisions. "
            "Focus on the highest-debt categories above.[/yellow]"
        )
    else:
        console.print(
            "[red]High debt — stop building, start deciding. The code you're writing "
            "is likely solving the wrong problem.[/red]"
        )

    # Identify worst categories
    worst = sorted(results.items(), key=lambda x: x[1]["debt_score"], reverse=True)
    console.print(f"\n[bold]Top Priority:[/bold] Address [bold]{worst[0][1]['name']}[/bold] first "
                  f"(debt score: {worst[0][1]['debt_score']}/5)")

    # Paydown recommendations
    console.print("\n[bold]Decision Debt Paydown Plan:[/bold]")
    for cat_key, r in worst[:3]:
        if r["debt_score"] > 2:
            cat = CATEGORIES[cat_key]
            console.print(f"\n  [bold]{r['name']}[/bold]:")
            # Find the lowest-scored questions
            min_score = min(r["scores"])
            for i, (q, s) in enumerate(zip(cat["questions"], r["scores"])):
                if s <= 2:
                    console.print(f"    → Fix: {q}")


def run_ai_recommendations(results: dict, project_name: str | None = None):
    """Use Claude to generate specific recommendations based on assessment results."""
    try:
        import anthropic
    except ImportError:
        console.print("[dim]Install anthropic package for AI recommendations: pip install anthropic[/dim]")
        return

    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print("[dim]Set ANTHROPIC_API_KEY for AI-powered recommendations[/dim]")
        return

    client = anthropic.Anthropic()
    context = f"Project: {project_name}\n" if project_name else ""
    context += f"Assessment results:\n{json.dumps(results, indent=2)}"

    console.print("\n[bold blue]Generating AI-powered recommendations...[/bold blue]\n")

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1500,
        system=(
            "You are a product strategy advisor. Given a Decision Debt assessment, "
            "provide 3-5 specific, actionable recommendations. Focus on the highest-debt "
            "categories. Be direct and concrete — no generic advice. Each recommendation "
            "should be something the team can do THIS WEEK."
        ),
        messages=[{"role": "user", "content": context}],
    )

    console.print(Panel(response.content[0].text, title="AI Recommendations", border_style="blue"))


def main():
    parser = argparse.ArgumentParser(description="Decision Debt Assessment Tool")
    parser.add_argument("--project", type=str, help="Name/description of the project to assess")
    parser.add_argument("--with-ai", action="store_true", help="Generate AI-powered recommendations")
    parser.add_argument("--output", type=str, help="Save results to JSON file")
    args = parser.parse_args()

    console.print(Panel.fit(
        "DECISION DEBT ASSESSMENT",
        subtitle="The hidden cost of moving fast without deciding clearly",
        style="bold",
    ))

    results = run_assessment(args.project)
    display_results(results, args.project)

    if args.with_ai:
        run_ai_recommendations(results, args.project)

    if args.output:
        with open(args.output, "w") as f:
            json.dump({"project": args.project, "results": results}, f, indent=2)
        console.print(f"\n[dim]Results saved to {args.output}[/dim]")


if __name__ == "__main__":
    main()
