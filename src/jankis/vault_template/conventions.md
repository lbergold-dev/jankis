---
summary: Rules for organizing the knowledge base (relation types, naming, splitting). Refine them when you learn something.
---
# Conventions

## Graph connections
- belongs_to:: [[00-me]]

## Relation types
- Choose the type that describes the link best, in snake_case. Before inventing one, check the map: if a type with the same meaning exists, reuse it (prefers_over, not also likes_more).
- One direction only: write a link once, in the more specific note, so that "note type target" reads as a sentence (python part_of coding). Never add the reverse (has_part) too: the map lists every link, and Obsidian draws it both ways.
- A skill is linked like a note, with its folder: studies uses [[skills/goodnotes]]. Write the link in the note whose topic the skill serves; skills hold no links themselves.
- Common examples: part_of (python part_of coding), belongs_to (coding belongs_to 00-me), prefers_over (uv prefers_over pip), related_to (only when nothing fits better).

## Naming and splitting
- Flat kebab-case names in English; headings name the topic, not a date.
- A section becomes its own note when it has its own topic that other notes could link to; in 00-me usually at about 4 to 7 facts. Decide by context. Big topics get a hub note. A detailed mission gets its own note (part_of 01-current-missions); its line with [expires] stays in 01-current-missions.
- Each fact lives in one place; elsewhere name the note instead of repeating the fact.
- Relations link whole notes ([[coding]]), never a section ([[coding#Python]]).

## Changing a rule
- The server rejects this note beyond 2,000 characters. So improve or merge rules instead of adding; keep this note short.
- A changed rule applies from now on. Do not rewrite other notes for it in a normal conversation; the maintenance run aligns them.
