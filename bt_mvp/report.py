from bt_mvp.workflow import ReviewResult


def _escape_markdown(value: str) -> str:
    value = " ".join(value.splitlines())
    for character in "\\`*_{}[]<>()#+!|":
        value = value.replace(character, f"\\{character}")
    return value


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
        "## Role outputs",
    ]
    for role in result.roles:
        lines.extend(
            [
                "",
                f"### {_escape_markdown(role.role_id)} (version {_escape_markdown(role.role_version)})",
                "",
                role.output.text.strip(),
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
            result.synthesis.output.text.strip(),
            "",
        ]
    )
    return "\n".join(lines)
