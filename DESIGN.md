# Design (v3, confirmed 2026-12-09)

Reference build: `~/work/wiki-ui-mockups/` (mockups A start page, B builds & people,
C machines map, short article `src/f_multi.html`, palettes `multipal.py`).

## World
Shuenrui's Algo Lab slide style: grid paper, ink outlines, isometric SVG blocks with
hatched shade side, pill labels. Motion only where it explains something (one
moving figure per page at most); `prefers-reduced-motion` shows the end state.

## Palettes
- Light = M2 "Pastel lab" (default). Dark = M3 "Dark neon" (`prefers-color-scheme: dark` + toggle).
- Exact values: `multipal.py` dict `P` keys `M2-pastel`, `M3-dark-neon`. All text pairs >= 4.5:1 (checked).

## Colour = meaning (never decoration)
- Sections: Models blue, Recipes yellow, Machines green, Builds & people red, Wiki ink.
- Source tags: we tested green, their docs / paper blue, user report yellow, broke red.
- Diagrams use the same four hues with the same meanings.

## Type
Inter (OFL), self-hosted. Tabular numerals for all numbers.

## Short page template
Crumb chip (section colour) > title + tabs (Article, Sources, History, Suggest an edit)
> lead (2 sentences) > 3 key numbers with source tags > one figure > Good for / Watch out
> Try it (recipes we measured) > Sources. Infobox on the right (phone: on top) with see-also.
Stub pages show a stub banner and the same parts that have data.

## Front page = folder-tree table of contents (approved 2026-12-09, "yeah this is great")
Reference: `~/work/wiki-ui-mockups/src/tree.html` + `tree.py`, screenshots in `out/tree/`.
Root folder "localhost wiki" -> bus line -> 8 chapter folders in one row -> open chapter shows indented
sub-folders (elbow lines) -> numbered items "01 Name" -> the open item's pages in a right column joined by
a bracket line. Folders open on click; pages link to their wiki page. Long lists collapse to "+ N more".
Mostly ink on paper inside a double-rule frame; colour only on the open chapter folder and on source tags.
Phone: vertical outline with the same icons and lines.
