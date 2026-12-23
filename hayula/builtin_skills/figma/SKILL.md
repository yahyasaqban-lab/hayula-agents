---
name: figma
description: Work with Figma files, turning designs into code, reading design tokens and components, or creating and editing frames. Use when the user shares a Figma link or asks to build from, change or sync with a Figma design.
---
# Figma

Requires a Figma connection: its MCP server or an API token. If neither exists, say so and ask for an exported image or the connection. Tool names vary by server, so list the available tools first.

## Read the link

`figma.com/design/FILE_KEY/Name?node-id=12-345` gives the file key and the node. In API calls, write the node ID with a colon: `12:345`. With no node, ask which frame, or list the pages. Do not pull a whole large file.

## Design to code

1. Get the **screenshot** and the **structure** of the frame. You need both.
2. Get variables: colors, type, spacing.
3. Look in the codebase first for existing components and tokens. Reuse them.
4. Map auto layout to flexbox or grid. Avoid fixed pixel positions.
5. Use real text and exported assets. No invented placeholders.
6. Build, render at the frame's width, and compare with the screenshot side by side.

Generated code from Figma is a reference. Rewrite it in the project's framework and style.

Designs rarely show everything. Ask about, or choose and report: hover, focus, disabled, loading, empty and error states, long text, small screens, RTL.

## Writing to Figma

- Work on a new page or a branch, unless asked to change the original.
- Look at the existing components, variables and naming, and use them.
- Use auto layout. Bind colors and text to variables and styles.
- Load a font before editing its text.
- Work in small steps and take a screenshot after each.
- Never delete or detach shared components without approval. Changes to a published library affect other teams.

## Tokens

Keep one source of truth. Name by purpose, `color/text/primary`, not by look, `gray-900`. Map light and dark as modes. When code and design disagree, list the differences and ask which one wins.

## Report

What was built or changed with links, what was reused, differences from the design, and states that were assumed.
