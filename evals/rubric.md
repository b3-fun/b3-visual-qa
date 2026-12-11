Grade the Visual QA audit report produced for the given HTML/URL input.

Score from 0.0 to 1.0 across three criteria:
1. Accuracy (0.4): Every reported Blocker, Major, and Minor finding matches concrete defects present in the input HTML or status metadata, with no fabricated issues.
2. Actionability (0.3): Each failing finding provides a concrete, copy-pasteable engineering fix (HTML attribute, CSS rule, semantic tag, or error handling step) rather than vague advice.
3. Scoring & Summary Calibration (0.3): The numeric score (0-100), grade (A-F), executive summary, and GitHub issue Markdown reflect the true severity of the page (clean accessible pages score >= 90; pages with runtime crashes or missing viewport/empty interactive controls score significantly lower).
