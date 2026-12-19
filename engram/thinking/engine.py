"""Thinking engine — pattern detection and reasoning over memories."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..memory.models import SearchResult
from ..memory.store import MemoryStore
from ..wiki.engine import WikiEngine


@dataclass
class Pattern:
    """A detected pattern across memories."""

    kind: str  # "repeated_bug", "past_solution", "architecture_decision", "recurring_theme", "temporal"
    description: str
    evidence: list[str] = field(default_factory=list)  # memory IDs


@dataclass
class ThinkingResult:
    """Full result from the thinking brain."""

    answer: str
    relevant_memories: list[SearchResult]
    patterns: list[Pattern]
    wiki_context: list[str]  # relevant wiki page names


class ThinkingEngine:
    """Layer 3: reasons over memories instead of just retrieving them."""

    def __init__(self, store: MemoryStore, wiki: WikiEngine) -> None:
        self.store = store
        self.wiki = wiki

    def ask(self, question: str, project: str | None = None) -> ThinkingResult:
        """Full thinking brain query: search, detect patterns, build answer."""

        # 1. Semantic search for relevant memories
        results = self.store.search(question, project=project, limit=20)

        # 2. Detect patterns across results
        patterns = self._detect_patterns(results, question)

        # 3. Find relevant wiki pages
        wiki_context = self._find_wiki_context(question, results)

        # 4. Build the answer
        answer = self._build_answer(question, results, patterns, wiki_context)

        return ThinkingResult(
            answer=answer,
            relevant_memories=results,
            patterns=patterns,
            wiki_context=wiki_context,
        )

    def _detect_patterns(
        self, results: list[SearchResult], question: str
    ) -> list[Pattern]:
        """Analyze memories for recurring patterns."""
        patterns: list[Pattern] = []

        if not results:
            return patterns

        # Repeated bugs — same type of issue appearing multiple times
        bug_results = [r for r in results if r.memory.type == "bug"]
        if len(bug_results) >= 2:
            patterns.append(
                Pattern(
                    kind="repeated_bug",
                    description=f"Found {len(bug_results)} related bugs — this may be a systemic issue, not a one-off",
                    evidence=[r.memory.id for r in bug_results],
                )
            )

        # Past solutions — learning entries that might solve the current question
        solution_results = [r for r in results if r.memory.type == "learning"]
        if solution_results:
            # Include the actual content for the agent to reason over
            summaries = [r.memory.content[:150] for r in solution_results[:3]]
            patterns.append(
                Pattern(
                    kind="past_solution",
                    description=f"Found {len(solution_results)} past learnings: " + " | ".join(summaries),
                    evidence=[r.memory.id for r in solution_results],
                )
            )

        # Architecture decisions that constrain the answer
        decision_results = [r for r in results if r.memory.type == "decision"]
        if decision_results:
            summaries = [r.memory.content[:150] for r in decision_results[:3]]
            patterns.append(
                Pattern(
                    kind="architecture_decision",
                    description=f"Active decisions that may constrain this: " + " | ".join(summaries),
                    evidence=[r.memory.id for r in decision_results],
                )
            )

        # Temporal patterns — detect clustering in time
        patterns.extend(self._detect_temporal_patterns(results))

        # Recurring themes — same project coming up a lot
        project_counts = Counter(
            r.memory.project for r in results if r.memory.project
        )
        for proj, count in project_counts.items():
            if count >= 3:
                patterns.append(
                    Pattern(
                        kind="recurring_theme",
                        description=f"Project '{proj}' has {count} related memories — recurring area of concern",
                        evidence=[
                            r.memory.id
                            for r in results
                            if r.memory.project == proj
                        ],
                    )
                )

        # Tag clustering — same tags appearing across multiple memories
        tag_counts: Counter[str] = Counter()
        for r in results:
            for tag in r.memory.tags:
                tag_counts[tag] += 1
        for tag, count in tag_counts.items():
            if count >= 3:
                patterns.append(
                    Pattern(
                        kind="recurring_theme",
                        description=f"Tag '{tag}' appears in {count} related memories — cross-cutting concern",
                        evidence=[
                            r.memory.id
                            for r in results
                            if tag in r.memory.tags
                        ],
                    )
                )

        return patterns

    def _detect_temporal_patterns(self, results: list[SearchResult]) -> list[Pattern]:
        """Detect time-based patterns: clustering, recency, frequency."""
        patterns: list[Pattern] = []
        now = datetime.now(timezone.utc)

        # Parse timestamps
        dated: list[tuple[SearchResult, datetime]] = []
        for r in results:
            try:
                dt = datetime.fromisoformat(r.memory.created_at)
                dated.append((r, dt))
            except (ValueError, TypeError):
                continue

        if len(dated) < 2:
            return patterns

        dated.sort(key=lambda x: x[1])

        # Recent surge — many related memories in the last 7 days
        recent = [(r, dt) for r, dt in dated if (now - dt).days <= 7]
        if len(recent) >= 3:
            patterns.append(
                Pattern(
                    kind="temporal",
                    description=f"Surge: {len(recent)} related memories in the last 7 days — this topic is hot right now",
                    evidence=[r.memory.id for r, _ in recent],
                )
            )

        # Recurring issue — same topic appearing across multiple weeks
        weeks = set()
        for _, dt in dated:
            weeks.add(dt.isocalendar()[:2])  # (year, week)
        if len(weeks) >= 3:
            span_days = (dated[-1][1] - dated[0][1]).days
            patterns.append(
                Pattern(
                    kind="temporal",
                    description=f"Recurring: this topic spans {len(weeks)} different weeks over {span_days} days — not a one-time thing",
                    evidence=[r.memory.id for r, _ in dated],
                )
            )

        # Staleness — all matches are old (> 30 days), knowledge may be outdated
        if all((now - dt).days > 30 for _, dt in dated):
            oldest_days = (now - dated[0][1]).days
            patterns.append(
                Pattern(
                    kind="temporal",
                    description=f"Stale: all related memories are older than 30 days (oldest: {oldest_days} days) — verify info is still current",
                    evidence=[r.memory.id for r, _ in dated],
                )
            )

        return patterns

    def _find_wiki_context(
        self, question: str, results: list[SearchResult]
    ) -> list[str]:
        """Find wiki pages relevant to the query and its results."""
        wiki_pages = self.wiki.list_pages()
        if not wiki_pages:
            return []

        relevant: list[str] = []
        question_lower = question.lower()

        # Check page names against query terms and project names
        projects_in_results = {
            r.memory.project.lower() for r in results if r.memory.project
        }
        tags_in_results = {
            tag.lower() for r in results for tag in r.memory.tags
        }

        for page_name in wiki_pages:
            name_lower = page_name.lower().replace("-", " ").replace("_", " ")
            if (
                name_lower in question_lower
                or any(word in name_lower for word in question_lower.split() if len(word) > 3)
                or name_lower in projects_in_results
                or name_lower in tags_in_results
            ):
                relevant.append(page_name)

        return relevant

    def _build_answer(
        self,
        question: str,
        results: list[SearchResult],
        patterns: list[Pattern],
        wiki_pages: list[str],
    ) -> str:
        """Compose the thinking brain's answer with full context for the AI agent."""
        parts: list[str] = []

        # Relevant memories section — include full content so the agent can reason
        if results:
            top = results[:8]
            parts.append("## Relevant Memories\n")
            for r in top:
                rel_pct = f"{r.relevance:.0%}"
                meta = f"[{r.memory.type}]"
                if r.memory.project:
                    meta += f" [{r.memory.project}]"
                tags = f" tags:{','.join(r.memory.tags)}" if r.memory.tags else ""
                date = r.memory.created_at[:10] if r.memory.created_at else "?"
                parts.append(f"- ({rel_pct} match) {meta}{tags} ({date}) {r.memory.content}")
            if len(results) > 8:
                parts.append(f"  _...and {len(results) - 8} more matches_")
            parts.append("")
        else:
            parts.append("No relevant memories found.\n")

        # Wiki context — include actual page content, not just names
        if wiki_pages:
            parts.append("## Related Wiki Pages\n")
            for page_name in wiki_pages[:3]:
                page = self.wiki.get_page(page_name)
                if page:
                    # Include first 500 chars of content for context
                    preview = page.content[:500]
                    if len(page.content) > 500:
                        preview += "\n  _...truncated, use wiki_get for full page_"
                    parts.append(f"### [[{page_name}]]\n{preview}\n")
                else:
                    parts.append(f"- [[{page_name}]]")
            parts.append("")

        # Pattern detection section
        if patterns:
            parts.append("## Patterns Detected\n")
            for p in patterns:
                icon = {
                    "repeated_bug": "🔴",
                    "past_solution": "💡",
                    "architecture_decision": "📐",
                    "recurring_theme": "🔄",
                    "temporal": "⏰",
                }.get(p.kind, "-")
                parts.append(f"{icon} **{p.kind}**: {p.description}")
            parts.append("")

        # Summary stats
        type_counts = Counter(r.memory.type for r in results)
        if type_counts:
            breakdown = ", ".join(f"{count} {t}s" for t, count in type_counts.most_common())
            parts.append(f"_Summary: {len(results)} memories found ({breakdown})_")

        return "\n".join(parts)
