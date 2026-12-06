# Portrait in Dots

A full-screen interactive WebGL portrait study built from the three supplied reference images.

## Run

- Open `portrait-in-dots-standalone.html` by double-clicking it. It embeds the dot data and portrait image; the Three.js module is loaded from jsDelivr, so an internet connection is required for that library.
- Or run `./run-local.sh` (or `python3 -m http.server 8000`), then open `http://localhost:8000`.

## Included

- `index.html` — project entry point
- `preview.html` — generated screenshot gallery
- `portrait-in-dots-standalone.html` — one-file build with embedded dot data and portrait texture
- `dots.bin` — 78,000 records, each 8 little-endian float32 values: position XYZ, normal XYZ, random, brightness
- `bust-mesh.glb` — extracted orthogonal silhouette-intersection mesh
- `assets/clay-front-1200x896.png`, `assets/clay-side-1200x896.png` — normalized clay source images
- `assets/*-mask.png`, `assets/*-cutout.png` — extracted clay masks and cutouts
- `assets/portrait-cutout.png`, `assets/portrait-mask.png` — transparent photo extraction and mask
- `build_assets.py`, `make_site.py` — reproducible asset/site build scripts
- `screenshots/` — generated stage previews

## Processing notes and honest limitations

- Both clay references were resized to 1200x896. The cutouts use the requested grayscale threshold `<226`, morphological gap closing, largest-component retention, and hole filling.
- The voxel bust uses 2.5-pixel vertical/front sampling, an intersection of the front and profile row extents, elliptical cross-sections, Gaussian smoothing, and marching cubes. The face region is intentionally flattened in the dot luminance field.
- The portrait cutout uses the black studio background as a trimap, closes small collar/neck gaps, keeps the largest connected subject, and feathers the alpha edge.
- **Depth Anything V2 Small ONNX inference was not run in this build.** The execution environment could not resolve/download the model weights, and `onnxruntime` was not installed. The generated geometry therefore comes from the two orthogonal silhouettes and clay shading, not model depth maps. The official model is available at [onnx-community/depth-anything-v2-small-ONNX](https://huggingface.co/onnx-community/depth-anything-v2-small-ONNX); install `onnxruntime` and fetch its ONNX model plus external data to add true depth inference.
- The 78,000 points are sampled across the mesh with a spatial rejection pass approximating blue-noise spacing; this is not a mathematically exact Poisson-disk solver.
- The final reveal is a point-to-photo flattening plus a circular-grid photo reveal. Fine animation timing and point shading can be tuned further in the source.
