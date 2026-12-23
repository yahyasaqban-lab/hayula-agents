---
name: algorithmic-art
description: Create generative and algorithmic art using p5.js or HTML5 Canvas with seeded randomness.
---

# Algorithmic Art Workflow

1. **Seeded Randomness:** Always use a deterministic PRNG seed so results are reproducible.
2. **Interactive Controls:** Expose key parameters (seed, palette, density, speed) via clean UI sliders or URL params.
3. **Performance:** Keep frame rates smooth (`requestAnimationFrame`), cap particle counts, and support high-DPI (`devicePixelRatio`) export.
