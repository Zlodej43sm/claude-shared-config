# Wiki page (Notion, Confluence): layout, edit, check on screen

Generic. Use it when a document lives on a wiki page instead of in a repo. The text can be right and the page still unreadable: the API returns text, readers see a layout. The rules for the content stay in `../SKILL.md`.

## 1. Layout
- **The answer comes first.** A callout of three or four bullets opens the page: what it is, who or what decides, the special case. Nothing stands above it; a table of contents goes under it, in a closed toggle.
- **A page that grew long gets a short version on top**, about one to three screens: how it works, setup, what the user gets, what changed, release and off switch, accepted limits, decisions, links. The old analysis moves below, in closed toggles, after one line: "Where they differ, the text above is right."
- **Tables use the full page width** with a width per column: narrow for names, numbers and links, wide for sentences. One fact per row; split a row that lists several attributes. Colour only the rows that carry the message.
- **A warning is a callout**, not a sentence between two tables ("When you edit the rule", "Off switch").
- **Define a short name once** ("Long Product Name (LPN)") and use it everywhere after that, in tables and headings too.
- Headings name the content in two to five words. A line that explains a word used in a table stands above the table.

## 2. Diagrams
- A page that shows Mermaid as code gets a rendered PNG. Keep the sources in **one** closed toggle, "Diagram sources (Mermaid)", after the last diagram.
- Draw for the page width: a flow goes left to right (`flowchart LR`) and is wider than tall. A tall `TD` chart fills the screen and leaves one side empty.
- Two or three short lines per box, the name in bold. Details that do not fit go into bullets under the picture.
- Text in the picture is about as large as the page text once it is scaled down. For a sequence diagram: `mirrorActors: false`, `messageFontSize` and `actorFontSize` 19, `actorMargin` 20.
- Render: `npx -y @mermaid-js/mermaid-cli@11.4.1 -i x.mmd -o x.png -c config.json -s 2 -b white -w <px>` (it downloads a package: ask first). A `;` in a sequence message breaks the parse; long notes need `<br/>`. Open the PNG before you upload it.

## 3. Screenshots
- Wait until the screen has finished loading, then capture at 2x and crop to the part the text talks about. Open each file: a blank, pale or cut image is common.
- Put related pictures side by side in columns, numbered, each with a caption that says what to look at.
- The caption or heading names the environment. No personal data, tokens or real customer rows.

## 4. Edit a page other people use
- Fetch the page first and keep that copy: it is the backup and the "before" of the check.
- Change it piece by piece. Never replace the whole content of a page that has comments: comments are tied to blocks, so they are lost with them.
- After the edit, fetch again and compare: the part you did not mean to touch is identical, and the number of comment threads is the same.
- A yes to publish the page is not a yes to announce it. Chat messages and comments need their own yes.

## 5. Check on screen, then say it is done
1. Open the page in a browser at a normal width (about 1300 px) and scroll from top to bottom with a screenshot per screen.
2. Look for: the summary not visible at once, a picture that fills the screen or has tiny text, narrow tables with wrapped cells, automatic links in the middle of names, raw markup, blurry images, one picture under another.
3. Fix, reload, look again. Reading the text through the API does not replace this step.
4. No browser or no sign-in: say that the look was not checked.

## 6. Notion markup
| Need | Write |
|---|---|
| Full-width table | `<table fit-page-width="true" header-row="true">`, then `<colgroup><col width="270" />…</colgroup>` |
| Coloured row | `<tr color="green_bg">` |
| Callout | `<callout icon="💡" color="blue_bg">` |
| Two columns | `<columns><column ratio="50">…</column>…</columns>` |
| Closed toggle | `<toggle color="gray">` with the title on its first line |
| Image | create a file upload, send the file to its URL, then `<image source="file-upload://<id>">caption</image>` |

- An edit matches the page text exactly as fetched, so copy it from the fetch, not from your draft.
- Upload slots expire. Create them when the files are ready.
- A name that looks like a domain (`Product.One`) becomes a link by itself, in headings too: use the short name.
- A toggle that someone opened stays open for that person. Closing it in your view does not close it for others.
