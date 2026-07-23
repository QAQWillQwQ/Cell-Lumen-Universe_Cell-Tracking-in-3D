# Copy-Paste Prompt for an Online Literature and Prior-Art Search

You are conducting a publication-grade literature, prior-art, and novelty audit of a single-frame 3-D fluorescence cell-center candidate detector called **Cell Lumen**. You must actively browse the web and scholarly databases. Do not rely on model memory when a primary source can be opened.

## Mandatory research rules

1. Search Crossref, PubMed, Google Scholar, Semantic Scholar, Web of Science or Scopus if available, IEEE Xplore, SpringerLink, ScienceDirect, Wiley, Nature, PLOS, BioMed Central, arXiv/bioRxiv, Google Patents, Espacenet, and WIPO.
2. Verify every title, author list, year, venue, volume, pages, DOI, and URL against a publisher page, Crossref, PubMed, or the original paper.
3. Read the methods, equations, figures, supplements, and cited predecessors. A title or abstract match is not enough.
4. Use backward and forward citation chaining from the closest papers.
5. Search patents and non-English literature as far as the available databases permit.
6. Distinguish all of the following:
   - an established theoretical primitive;
   - a standard primitive with a custom implementation;
   - partial borrowing or a close adaptation;
   - a direct or complete reproduction;
   - an independently written implementation of known ideas;
   - a potentially novel formula, decision rule, or combination;
   - a novelty claim that remains unproven because the search is incomplete.
7. “No identical paper was found” is not proof of worldwide novelty. State search limits explicitly.
8. Do not assign a fictitious numerical “originality percentage.” Assess theoretical novelty, implementation provenance, and system-level novelty on separate axes.
9. Do not use the previously published **Cell Universe** paper as evidence for the origin or originality of the brightness detector. It does not describe this Cell Lumen algorithm.
10. Cell Lumen is a **single-frame candidate detector**, not a complete cell-tracking or lineage algorithm. Tracking papers may be relevant to detection front ends, but temporal association, mitosis, lineage, and physics must not be attributed to Cell Lumen.

## Objective

Determine, component by component, which parts of the following implemented pipeline are established prior art, which are custom implementations of prior art, which closely reproduce a published method, and which exact rules or combinations may constitute defensible research contributions.

The primary design goal is **extremely high recall (ideally zero missed cells), while allowing a controlled number of extra candidates**. The output is a set of candidate centers and approximate ellipsoid radii, not a final semantic segmentation or lineage.

## Scope boundary and configuration resolution

The audited configuration is:

```text
/Users/wangyiding/CellUniverse/C++/config/C.elegans developing embryo/Concentrated/C_elegans_DensityAuto_Best.yaml
```

It is a wrapper containing several runtime density profiles. Standalone `--cell-lumen` resolves the wrapper's default profile:

```text
F001_084_cell_lumen_v107_density_guarded_no_miss.expanded_config
```

Standalone Cell Lumen does **not** dynamically switch among the four wrapper profiles on successive frames. Dynamic profile switching belongs to the full Cell Universe run. Cell Lumen nevertheless has a separate path-name heuristic, `inferDatasetProfile(imageFile)`, which labels paths containing `FLUO-N3DH-CE` as `celegans_embryo`. The YAML explicitly overrides the principal seed, split, and deduplication values described below.

The standalone call chain is:

```text
main --cell-lumen
  -> load the default expanded configuration
  -> CellLumen::buildInitialCsvForFrame(input TIFF, output CSV)
  -> load the raw TIFF stack
  -> CellLumen::detectCellsInVolume(raw volume)
  -> save candidate CSV and preview images
```

The following are outside this audit: cross-frame identity matching, motion prediction, stochastic optimization, division decisions, daughter assignment, lineage construction, temporal repair, fusion with existing tracked cells, and biophysical lineage constraints. Configuration keys beginning with `fusion...` are consumed by the full Cell Universe integration and are not part of the standalone brightness detector.

## Exact implemented Cell Lumen pipeline

### Stage 0 — Raw input and physical coordinates

- Read all TIFF pages with OpenCV `imreadmulti`.
- Convert three-channel pages to grayscale and then to `float32`.
- Run detection on raw intensity values; there is no normalization or Cell Universe preprocessing before standalone detection. Preview normalization is visualization-only.
- Coordinates use raw pixels in X and Y.
- Use `zScale = 7`, so internal geometry is `(x, y, 7*z_slice)`.
- CSV output divides the internal Z coordinate by 7.
- Add a fixed `zCenterOffsetScaled = 3`, equivalent to about 0.4286 raw Z slices.

### Stage 1 — Per-slice band-pass-like local contrast

For each raw Z slice `I_z(x,y)`:

```text
S_z = Gaussian2D(I_z, sigma_signal = 4)
B_z = Gaussian2D(I_z, sigma_background = 14)
C_raw,z = max(S_z - B_z, 0)
N = 99.5th percentile of all nonzero C_raw values in the 3-D stack
C_z = clamp(C_raw,z / N, 0, 1)
```

This is a difference of two 2-D Gaussian-smoothed slices, not a 3-D Gaussian, LoG detector, or automatic scale-space detector.

### Stage 2 — Seed threshold and permissive foreground mask

```text
T_seed = max(0.08, nonzero_percentile(C, 82.5%))
T_mask_raw = max(0.025, nonzero_percentile(C, 94%))
T_mask = min(T_mask_raw, 0.95*T_seed)
```

Because the 94th percentile is normally greater than or equal to the 82.5th percentile, the last clamp often makes the effective mask threshold `0.95*T_seed` in this profile.

### Stage 3 — Three-dimensional local-maximum markers

- Inspect voxels with `C >= T_seed`.
- Accept a voxel as a local maximum if no voxel in its 3×3×3 neighborhood is strictly brighter.
- Equal-valued plateaus may yield multiple maxima.
- By default, exclude the first and last Z slices and the outermost X/Y boundary pixels.
- Sort peaks by descending contrast; resolve equal values deterministically by Z, Y, and X.
- Keep no more than 650 seeds.

### Stage 4 — Two-distance seed suppression with a line-valley test

Process peaks from strongest to weakest using scaled 3-D distance:

- If a new peak is within 10 units of an accepted seed, discard it unconditionally.
- If it is more than 10 but no more than 20 units away, sample the minimum normalized contrast along the straight 3-D line joining the two peaks. Keep both only if

```text
min(peak_value_1, peak_value_2) - line_minimum >= 1.0.
```

- If it is farther than 20 units away, it is not suppressed by this rule.

Because normalized contrast is clamped to [0,1], a valley-drop threshold of 1.0 is extremely strict and makes this rule behave almost like strong peak suppression within 20 scaled units.

### Stage 5 — Anisotropic distance to the foreground boundary

Define foreground as `C >= T_mask`.

- Identify foreground voxels touching background or the image exterior under 6-connectivity; initialize their distance to zero.
- Run a multi-source Dijkstra propagation through foreground.
- An X/Y step costs 1; a Z step costs 7.
- The result `D_boundary(x)` is an anisotropic 6-neighbor graph/geodesic distance, not an exact Euclidean distance transform.

### Stage 6 — Custom marker-controlled competitive priority growth

Put all seeds into one global max-priority queue. For a voxel `x` competing on behalf of seed `s`, use:

```text
P(x,s) = 0.1 * D_boundary(x)
       + 1.0 * C(x)
       - 0.01 * d_scaled(x,s) / 30.
```

Growth behavior:

- Propagate over 26-neighbor adjacency.
- A voxel must satisfy `C(x) >= T_mask`.
- A voxel must be within a scaled distance of 30 from its originating seed.
- Globally pop the currently highest-priority queue node.
- The first seed to pop an unlabeled voxel owns it permanently; later seeds cannot overwrite it.
- Ties are deterministic by priority, seed index, Z, Y, and X.
- No explicit watershed ridge or dam label is retained.

This is not the Vincent–Soille immersion algorithm and does not call OpenCV `cv::watershed`. The most accurate description is **custom three-dimensional marker-controlled competitive priority region growing, inspired by watershed flooding and seeded region growing**.

### Stage 7 — Basin qualification, centers, radii, and image-only priors

The default basin-size threshold is 2,600 voxels. Count basins that meet 2,600:

- if fewer than 100 qualify, keep the 2,600-voxel threshold;
- if at least 100 qualify, relax the threshold to 800 voxels.

For every retained seed-owned basin:

```text
component_center = 0.7 * contrast-excess-weighted centroid
                 + 0.3 * unweighted voxel centroid
final_center = 0.9 * component_center + 0.1 * seed position
```

The contrast-excess weight is `max(C - T_mask, 1e-4)`.

Approximate ellipsoid radii combine bounding-box half-extents, scaled voxel volume, equivalent-sphere radius, fill ratio, and agreement between the equivalent and axis radii. Multiply by an inflation factor of 1.05, then clamp:

```text
major radius: [18, 52]
middle radius: [17, 52] and <= major
minor radius: [14, 46] and <= major
```

Apply single-frame image/geometric gates:

- scaled center Z must lie in [45,195];
- top-10%-inside intensity minus shell mean must be at least 35;
- candidate mean minus shell mean must be at least -5;
- shell radii are 1.05× to 1.35× the candidate ellipsoid;
- reject through the biological-tiny branch only when both `voxelCount < 500` and component-span radius `< 0.7*16 = 11.2`; neither condition triggers this branch alone;
- in sparse fields of at most 20 candidates, a candidate with at most 1,800 voxels, top-10% intensity at most 125, and mean intensity at most 55 can be rejected as a tiny artifact;
- merge extremely near duplicates at distance 1;
- only at candidate counts 125–160, and only if the near-pair/count ratio is at least 0.32, increase that duplicate distance to 10.5.

These are image-only “biological priors”; they do not use lineage, motion, cell division, or physics.

### Stage 8 — Parallel raw-intensity percentile connected-component candidates

Independently evaluate these 12 high percentiles on the raw volume:

```text
99.20, 99.15, 99.10, 99.05, 99.00, 98.95,
98.90, 98.60, 98.30, 98.00, 97.70, 97.40.
```

For each percentile `p`:

```text
T_high = raw-stack percentile(p)
T_low = 0.5*T_high
```

Then:

- extract 3-D connected components at both thresholds;
- require a high component to contain at least 18 voxels;
- require a low component to contain at least 500 voxels and to contain a strong high-component center in its bounding box;
- optionally split a low component containing multiple strong seeds;
- perform adaptive seed merging and adaptive deduplication;
- prune satellite-like candidates, merge likely fragments, and apply the same image-only priors.

Fragment merging is enabled only while the input candidate count is at most 40.

For C. elegans, adaptive parameters based on strong-seed count are:

```text
<180 seeds: seed merge 22; dedup distance 18; dedup radius scale 0.60
180–299:    seed merge 16; dedup distance 5.8; dedup radius scale 0.30
>=300:      seed merge 7;  dedup distance 1.2; dedup radius scale 0.06
```

Score every percentile candidate set:

```text
score = 0.42*N
      + 0.20*median_major_radius
      + 0.020*median(top10MinusShell)
      + 0.010*median(meanMinusShell)
      - 2.50*N_minor_at_floor
      - 1.25*N_very_small
      - 3.00*N_very_large
      - 0.05*N_near_pairs
      - 1.75*N_flattened
      - 1.25*N_tiny_fragments
      - 22*mean_voxel_penalty
      + 10.25*(p - 99.0).
```

Under configured count conditions, apply a quadratic overgrowth penalty with weight 500 if a lower-threshold set grows beyond 1.03 times the first candidate count.

### Stage 9 — Candidate-source selection

The profile has:

```text
seededWatershedPreferOverPercentile = false
seededWatershedPreferBaseCountMin = 1
seededWatershedPreferBaseCountMax = 10000
```

The code first finds the best percentile set. If its count is in [1,10000], it replaces that set with the primary priority-grown candidates. Thus the primary candidate source is normally the custom seeded-watershed-style detector even though all percentile sets are computed.

The empty-percentile error check occurs before this replacement, so the percentile path is still a structural dependency: if all percentile sets are empty, the current code may throw even if primary priority-grown candidates exist.

The separate normal watershed-rescue switch is disabled.

### Stage 10 — LowRescue: a complete second, looser detector pass

LowRescue temporarily changes parameters and calls the entire priority-growth detector again:

```text
seed percentile: 82.5 -> 70
minimum basin voxels: 2600 -> 800
minimum seed distance: 20
close-seed minimum distance: 10
minimum line-valley drop: 1
```

No base-count gate is configured; C++ defaults are -1/-1, so LowRescue is permitted on every frame.

Postprocess the second-pass candidates as follows:

1. For each existing primary candidate, combine all LowRescue candidates within distance 24 and move the existing center to their voxel-count-weighted centroid.
2. Before clustering, use soft gates of at least 400 voxels and `top10MinusShell >= 57`.
3. Form single-link clusters at distance 20 and replace each cluster by a voxel-count-weighted candidate.
4. Sort clusters primarily by greatest distance from the current accepted set.
5. Add a cluster only if it has at least 800 voxels, `top10MinusShell >= 65`, and distance greater than 28 from every accepted candidate.
6. Add at most 20 candidates per frame.

LowRescue therefore both refines existing centers and adds distant weak candidates.

### Stage 11 — Detector-tail merge and local refinement

1. Merge candidate centers within distance 5 using voxel-count-weighted centers and maximum radii.
2. For each candidate, inspect a scaled-radius-28 local sphere in the raw volume.
3. Compute the local raw-intensity 75th percentile.
4. Compute a weighted centroid using `max(raw - threshold, 0) + 1e-3`.
5. Apply full X/Y displacement, but set the Z blend to zero, so this stage does not move Z.
6. Merge candidates within distance 5 again after refinement.

### Stage 12 — Positive-only Z-column refinement before collapse

Run only when the current candidate count is 1–90:

- X/Y radius = 12;
- Z half-window = 42 scaled units, approximately 6 raw slices;
- for every slice, collect raw values in the X/Y disk, compute their median and 70th-percentile cutoff, average values above the cutoff, and define `sliceScore = max(topMean - median, 0)`;
- a candidate slice score must be at least 35% of the best slice score;
- estimate the proposed Z from the retained slices using `sliceScore^2` as position weights;
- maximum movement = 32 scaled units;
- center blend = 1;
- only positive Z shifts are allowed.

### Stage 13 — Bright-pair midpoint rescue

Run only when the current candidate count is 35–90:

- examine candidate pairs separated by 34–48 scaled units;
- test raw-image evidence near their midpoint;
- require `top10MinusShell >= 55`;
- set each midpoint radius to 0.85 times the mean of the corresponding two parent radii;
- keep newly added midpoint candidates at least 18 units apart;
- add at most 4.

### Stage 14 — Initial-spacing cluster collapse

Run when the current candidate count is 1–63 and a cluster contains at least two members.

The configured initial CSV contains four starting centers. It is used only to estimate an early spacing scale:

```text
upper median of the four nearest-neighbor distances ≈ 208.643
208.643 * link scale 0.18 ≈ 37.56
clamp to [24,34] -> effective link distance = 34
```

In the current configuration, the maximum clamp means that the specific initial coordinates do not change the effective value from the fallback fixed distance of 34. The CSV activates initial-prior semantics; it is not current-frame ground truth and is not a tracking operation.

Collapse behavior:

- build single-link groups with link distance 34;
- skip the whole collapse if the number of groups exceeds 25;
- for input counts 55–63, a group-diameter guard can skip the whole collapse if a bridge group exceeds diameter 64;
- do not collapse an individual group beyond maximum diameter 64;
- use a cross-sectional slab valley guard with cross radius 6, at least 3 voxels per slab, and maximum middle/end ratio 0.85 to block merging across a sufficiently dark bridge;
- use a raw-intensity support mask based on the frame-wide 93.5th percentile inside a padded local box;
- enable density-supported centroid estimation and moment radii with sigma scale 2.2;
- disable the density two-lobe guard and the simpler line-valley guard;
- enable ambiguous-member addback for pre-collapse counts 26–63: group diameter at least 24, member distance from the merged centroid at least 10, `top10MinusShell >= 45`, at most one addback per group and eight per frame.

This stage consolidates multiple internal brightness peaks belonging to one large early C. elegans nucleus. It is a single-frame candidate consolidation step, not a lineage merge.

### Stage 15 — Post-collapse add-only Z-peak split

Run only when the post-collapse count is 20–52:

- add-only; at most 8 additions;
- parent major radius at least 18;
- X/Y search radius 22;
- raw-intensity quantile 0.76;
- secondary peak score at least 42% of the primary score;
- scaled Z separation 16–58;
- prefer a local three-dimensional centroid;
- new radius scale 0.82.

### Stage 16 — Final positive-shift Z-profile rescue

This stage is available at all candidate counts:

- X/Y radius 22;
- Z half-window 42 scaled units;
- raw-intensity quantile 0.76;
- secondary-slice score at least 72% of the primary score;
- only positive Z shifts of 8–42 scaled units;
- distance at least 6 from existing candidates;
- base maximum of 4 additions;
- evidence boost can increase the maximum to 12 when the priority ratio is at least 0.55;
- radius scale 0.9;
- shift-priority weight -1, favoring smaller valid shifts when other evidence is similar.

### Stage 17 — Output

Sort and deterministically rename candidates, convert scaled Z back to CSV slice coordinates, and save centers, approximate radii, voxel counts, raw mean intensity, shell statistics, CSV, and preview images.

## Branches present in the code but inactive for this C. elegans profile

Do not describe these as executed algorithm stages:

- fine-shape mask model/export;
- a separate local-max seed branch inside the percentile detector;
- normal watershed rescue;
- experimental connected-basin watershed merge (default off and absent from the YAML);
- experimental distance-core center (default off and absent from the YAML);
- inclusion of outer X/Y or first/last-Z maxima;
- final weak-satellite filter;
- sparse isolated-floor filter;
- generic cluster-centroid recall rescue;
- generic fixed cluster collapse (initial-prior mode is used instead);
- post-collapse Z-column refinement;
- final low-density artifact filter;
- final dominated-duplicate filter;
- density two-lobe guard;
- simple line-valley collapse guard.

## Plain-language explanation of the watershed-like stage

Imagine two touching fluorescent nuclei appearing as one continuous bright blob. Thresholding alone returns one blob. The detector plants one marker at each strong internal brightness peak. Multiple teams then expand from the markers and compete for voxels. Voxels that are bright, lie deep inside the foreground, and are not too far from the team's marker receive higher priority and are claimed earlier. When teams meet, first arrival determines ownership. This partitions one connected bright blob into seed-owned basins.

It is more accurate to call the implementation **priority-based territorial competition** than literal water flooding. The watershed analogy explains marker-controlled competition; the actual behavior is determined by the custom priority, hard foreground mask, maximum seed radius, first-arrival rule, and later rescue/consolidation stages.

## Current local code-provenance evidence

Local Git history reports:

- the principal marker-guided detector appeared in commit `f0a430fb` on 2026-05-23;
- commit `eb135c1` on 2026-05-24 refined marker watershed behavior, boundary distance, adaptive voxel thresholds, and LowRescue;
- no `cv::watershed` call was found;
- no third-party source header, external copyright notice, `ported from`, `adapted from`, or paper-pseudocode attribution was found in the detector source.

This supports “the current C++ implementation appears independently written,” but it does not establish mathematical or scholarly novelty.

## Questions the online audit must answer

### A. Earliest and closest prior art

For every pipeline stage, find:

1. the earliest defensible theoretical source;
2. the earliest application to image segmentation;
3. the earliest application to cells or nuclei;
4. the closest method in 3-D fluorescence microscopy;
5. the closest method in embryo nuclei detection or tracking;
6. the closest patent claim, if any.

### B. Exact-equivalence search

Search specifically for prior publications or patents containing any of these exact or near-exact ideas:

- a region-growing priority that combines distance to the foreground boundary, local contrast, and distance to the originating marker;
- the exact or proportional formula `w_d D_boundary + w_c C - w_s d_seed/R`;
- seed suppression using two distance bands plus the minimum value along the straight line between peaks;
- count-triggered relaxation of a minimum basin volume;
- a full second, lower-seed-threshold watershed pass that both refines primary centers and adds distant candidates;
- initial-cell-spacing-scaled single-link collapse of brightness fragments;
- a cross-sectional slab valley guard for deciding whether candidate centers belong to one cell or two;
- positive-only Z correction followed by post-collapse Z-peak and Z-profile candidate rescue;
- a high-recall, extra-tolerant detector explicitly optimized for zero misses before downstream tracking.

For every close match, show the original equation or algorithm text, page/section/figure, and explain exact similarities and differences.

### C. Reproduction assessment

Decide whether any Cell Lumen stage is:

- a direct reproduction of one published algorithm;
- a parameterized adaptation;
- a new implementation of a known family;
- or a potentially distinct decision rule/combination.

Do not infer conscious borrowing merely from conceptual similarity. Separate “conceptual prior art exists” from “the code copied or reproduced this paper.”

### D. Defensible contribution statement

Assess whether the following claims survive the search:

1. The exact three-term anisotropic competitive priority is a new implementation detail.
2. The density-adaptive basin-qualification rule is novel or only an obvious heuristic.
3. The complete primary-plus-LowRescue policy is a publishable systems contribution.
4. The initial-spacing collapse, slab guard, ambiguous addback, and Z rescues form a novel failure-conditioned consolidation policy.
5. The whole high-recall orchestration is sufficiently distinct from existing cell/nucleus detectors to support a methods paper.

For each, return `supported`, `partially supported`, `not supported`, or `unresolved`, with evidence.

## Required output format

### 1. Executive verdict

State, without a numerical originality percentage:

- whether seeded watershed is prior art;
- whether the implementation is a direct reproduction of any identified paper;
- which exact elements are standard;
- which elements are custom but likely obvious;
- which combinations remain plausible contributions;
- what cannot be claimed.

### 2. Component-by-component evidence table

Use these columns:

```text
Cell Lumen component
Exact implemented behavior
Earliest prior art
Closest cell/3-D microscopy prior art
Similarity
Critical difference
Classification
Verified DOI/URL
Primary-source quotation or page/section
Confidence
```

### 3. Seeded-watershed history and terminology

Explain the distinct lineages of:

- the original image watershed;
- marker-controlled morphological watershed;
- immersion watershed;
- topographic distance;
- seeded region growing;
- priority flood/competitive growth;
- distance-transform-guided splitting;
- watershed applied to clustered nuclei and 3-D fluorescence images.

Then recommend the most accurate name for Cell Lumen.

### 4. Closest-method deep comparisons

For at least the ten closest papers or patents, compare their inputs, markers, foreground definition, priority/topography, adjacency, anisotropy, stop conditions, output, rescue stages, and temporal use with Cell Lumen.

### 5. Claim-safety matrix

Provide three lists:

- claims safe now;
- claims safe only after ablation and additional searching;
- claims that should not appear in the paper.

### 6. Publication wording

Draft:

- a conservative Methods paragraph;
- a Related Work paragraph with verified citations;
- a Contribution paragraph;
- a limitations paragraph;
- one terminology recommendation.

Start from this conservative wording, but revise it based on the search:

> We developed a custom three-dimensional marker-controlled competitive region-growing detector inspired by watershed flooding and seeded region growing. Markers were extracted as local maxima from a band-pass-like local-contrast volume. Within a permissive foreground mask, labels were propagated using a global max-priority queue whose priority combined anisotropic distance to the foreground boundary, local contrast, and distance from the originating marker. This procedure is not an implementation of the classical immersion watershed transform. The methodological contribution lies in the custom priority, density-adaptive qualification, and failure-conditioned high-recall rescue and consolidation policy rather than in Gaussian filtering, thresholding, watershed, or region growing themselves.

### 7. Verified bibliography

Return a clean bibliography with verified publisher/Crossref/PubMed links. Mark any metadata that could not be verified rather than silently guessing.

### 8. Search log and residual uncertainty

List databases, exact queries, date searched, inclusion/exclusion criteria, citation chains followed, patents reviewed, and unresolved gaps. This is necessary before making a “first” or “novel” claim.

## Candidate references to verify, correct, expand, or reject

These are search seeds, not asserted verified citations:

1. Beucher, S.; Lantuéjoul, C. “Use of Watersheds in Contour Detection” (1979), no standard DOI known.
2. Meyer, F.; Beucher, S. “Morphological Segmentation” (1990). `10.1016/1047-3203(90)90014-M`
3. Vincent, L.; Soille, P. “Watersheds in Digital Spaces: An Efficient Algorithm Based on Immersion Simulations” (1991). `10.1109/34.87344`
4. Meyer, F. “Topographic Distance and Watershed Lines” (1994). `10.1016/0165-1684(94)90060-4`
5. Adams, R.; Bischof, L. “Seeded Region Growing” (1994). `10.1109/34.295913`
6. Rosenfeld, A.; Pfaltz, J. L. “Sequential Operations in Digital Picture Processing” (1966). `10.1145/321356.321357`
7. Borgefors, G. “Distance Transformations in Digital Images” (1986). `10.1016/S0734-189X(86)80047-0`
8. Vincent, L. “Morphological Grayscale Reconstruction in Image Analysis” (1993). `10.1109/83.217222`
9. Soille, P. *Morphological Image Analysis*, 2nd ed. (2003). `10.1007/978-3-662-05088-0`
10. Marr, D.; Hildreth, E. “Theory of Edge Detection” (1980). `10.1098/rspb.1980.0020`
11. Lindeberg, T. “Feature Detection with Automatic Scale Selection” (1998). `10.1023/A:1008045108935`
12. Crocker, J. C.; Grier, D. G. “Methods of Digital Video Microscopy for Colloidal Studies” (1996). `10.1006/jcis.1996.0217`
13. Otsu, N. “A Threshold Selection Method from Gray-Level Histograms” (1979). `10.1109/TSMC.1979.4310076`
14. Canny, J. “A Computational Approach to Edge Detection” (1986). `10.1109/TPAMI.1986.4767851`
15. Cheezum, M. K.; Walker, W. F.; Guilford, W. H. “Quantitative Comparison of Algorithms for Tracking Single Fluorescent Particles” (2001). `10.1016/S0006-3495(01)75884-5`
16. Smal, I. et al. “Quantitative Comparison of Spot Detection Methods in Fluorescence Microscopy” (2010). `10.1109/TMI.2009.2025127`
17. Malpica, N. et al. “Applying Watershed Algorithms to the Segmentation of Clustered Nuclei” (1997). `10.1002/(SICI)1097-0320(19970801)28:4<289::AID-CYTO3>3.0.CO;2-7`
18. Wählby, C. et al. “Algorithms for Cytoplasm Segmentation of Fluorescence Labelled Cells” (2002). `10.1155/2002/745921`
19. Lin, G. et al. “A Hybrid 3D Watershed Algorithm Incorporating Gradient Cues and Object Models for Automatic Segmentation of Nuclei in Confocal Image Stacks” (2003). `10.1002/cyto.a.10079`
20. Yang, F. et al. “Cell Segmentation, Tracking, and Mitosis Detection Using Temporal Context” (2005). `10.1007/11566465_38`
21. Carpenter, A. E. et al. “CellProfiler: Image Analysis Software for Identifying and Quantifying Cell Phenotypes” (2006). `10.1186/gb-2006-7-10-r100`
22. Meijering, E. “Cell Segmentation: 50 Years Down the Road” (2012). `10.1109/MSP.2012.2204190`
23. Santella, A. et al. “A Hybrid Blob-Slice Model for Accurate and Efficient Detection of Fluorescence Labeled Nuclei in 3D” (2014). `10.1186/1471-2105-15-283`
24. Toyoshima, Y. et al. “Accurate Automatic Detection of Densely Distributed Cell Nuclei in 3D Space” (2016). `10.1371/journal.pcbi.1004970`
25. Stegmaier, J. et al. “Real-Time Three-Dimensional Cell Segmentation in Large-Scale Microscopy Data of Developing Embryos” (2016). `10.1016/j.devcel.2015.12.028`
26. Tinevez, J.-Y. et al. “TrackMate: An Open and Extensible Platform for Single-Particle Tracking” (2017). `10.1016/j.ymeth.2016.09.016`
27. Gamarra, M. et al. “Split and Merge Watershed: A Two-Step Method for Cell Segmentation in Fluorescence Microscopy Images” (2019). `10.1016/j.bspc.2019.101575`
28. Bao, Z. et al. “Automated Cell Lineage Tracing in Caenorhabditis elegans” (2006). `10.1073/pnas.0511111103`
29. Keller, P. J. et al. “Reconstruction of Zebrafish Early Embryonic Development by Scanned Light Sheet Microscopy” (2008). `10.1126/science.1162493`
30. Amat, F. et al. “Fast, Accurate Reconstruction of Cell Lineages from Large-Scale Fluorescence Microscopy Data” (2014). `10.1038/nmeth.3036`
31. Maška, M. et al. “A Benchmark for Comparison of Cell Tracking Algorithms” (2014). `10.1093/bioinformatics/btu080`
32. Ulman, V. et al. “An Objective Comparison of Cell-Tracking Algorithms” (2017). `10.1038/nmeth.4473`

## Recommended search strings

Use combinations and spelling variants, not only these exact strings:

```text
"marker-controlled" priority queue contrast "distance to boundary" seed distance 3D nuclei
"seeded region growing" adaptive minimum volume low threshold rescue microscopy
watershed local contrast distance transform seed penalty nuclei segmentation
"competitive region growing" distance transform fluorescence nuclei 3D
"priority flood" marker distance boundary contrast cell nucleus
"C. elegans" nuclei detection z profile rescue
fluorescence "secondary z peak" nucleus detection
"initial spacing" cluster collapse nuclei detection
"high recall" candidate generation watershed cell tracking
patent watershed distance transform seeded region growing fluorescence nuclei
```

End the audit with a direct answer to this question:

> Based on verified primary sources—not model memory—what parts of Cell Lumen are established prior art, what parts are independently implemented but conceptually known, what parts closely reproduce another method, and what exact formulae or failure-conditioned combinations remain plausible, defensible contributions? State what additional experiments and searches are required before the manuscript can use the words “novel,” “first,” or “original.”
