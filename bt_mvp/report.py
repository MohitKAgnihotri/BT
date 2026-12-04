from bt_mvp.workflow import ReviewResult
import re


def _escape_markdown(value: str) -> str:
    value = " ".join(value.splitlines())
    for character in "\\`*_{}[]<>()#+!|":
        value = value.replace(character, f"\\{character}")
    return value


def _inert_output(text: str) -> str:
    longest_backtick_run = max(
        (len(match.group()) for match in re.finditer(r"`+", text)),
        default=0,
    )
    fence = "`" * max(3, longest_backtick_run + 1)
    return f"{fence}\n{text}\n{fence}"


def render_report(result: ReviewResult) -> str:
    page = result.page
    version = page.version if page.version is not None else "not provided"
    lines = [
        "# Technical Design Review",
        "",
        "> Evidence references are model-provided and unverified; automated citation verification was not performed.",
        "> This report provides decision support only. No human decision was made.",
        "",
        "## Source",
        "",
        f"- Title: {_escape_markdown(page.title)}",
        f"- Page ID: {_escape_markdown(page.page_id)}",
        f"- Content type: {_escape_markdown(page.content_type)}",
        f"- Version: {_escape_markdown(version)}",
        f"- URL: {_escape_markdown(page.source_url)}",
        f"- Retrieved at: {page.retrieved_at.isoformat()}",
        "",
        "## Review metadata",
        "",
        f"- Agent: {_escape_markdown(result.agent_name or 'unknown')} "
        f"(version {_escape_markdown(result.agent_version or 'unknown')})",
        "- Role prompt digests below are SHA-256 of the exact prompt text sent to the agent.",
        "",
        "## Role outputs",
    ]
    for role in result.roles:
        lines.extend(
            [
                "",
                f"### {_escape_markdown(role.role_id)} (version {_escape_markdown(role.role_version)})",
                "",
                f"Prompt digest: `{role.prompt_digest}`",
                "",
                _inert_output(role.output.text.strip()),
            ]
        )
    lines.extend(
        [
            "",
            "## Synthesis",
            "",
            f"### {_escape_markdown(result.synthesis.role_id)} "
            f"(version {_escape_markdown(result.synthesis.role_version)})",
            "",
            f"Prompt digest: `{result.synthesis.prompt_digest}`",
            "",
            _inert_output(result.synthesis.output.text.strip()),
            "",
        ]
    )
    decision = result.human_decision
    if decision is not None:
        lines.extend(
            [
                "",
                "## Human decision",
                "",
                f"- Outcome: {_escape_markdown(decision.outcome)}",
                f"- Decided by: {_escape_markdown(decision.decided_by)}",
                "",
                _inert_output(decision.rationale.strip() or "(no rationale given)"),
                "",
            ]
        )
    return "\n".join(lines)
