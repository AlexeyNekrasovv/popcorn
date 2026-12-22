import * as THREE from 'three';
import { mergeGeometries, mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { ImprovedNoise } from 'three/examples/jsm/math/ImprovedNoise.js';
import { makeNoise3D } from './noise.js';

const noise = new ImprovedNoise();

// Spherical UV projection. The shapes here are blobs generated in code,
// so there are no authored UVs — but a bump map still needs some. Polar
// distortion does not matter for isotropic grain noise.
export function applySphericalUVs(geo) {
  const pos = geo.attributes.position;
  const uv = new Float32Array(pos.count * 2);
  const v = new THREE.Vector3();

  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i).normalize();
    uv[i * 2] = Math.atan2(v.z, v.x) / (Math.PI * 2) + 0.5;
    uv[i * 2 + 1] = Math.asin(THREE.MathUtils.clamp(v.y, -1, 1)) / Math.PI + 0.5;
  }

  geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  return geo;
}

/* ------------------------------------------------------------------ *
 * Corn kernel
 * A real kernel is a teardrop: sharp tip where it sat on the cob,
 * widest ~60% up, flattened in one axis, with a shallow concave
 * dent on the germ face and the beginning of the sprout at the top.
 * ------------------------------------------------------------------ */

// [radius, height] profile, revolved around Y. Height 0..1 = length.
// Narrow, tapered lower half + widest point ~65% up = a real kernel.
const KERNEL_PROFILE = [
  [0.000, 0.000],
  [0.040, 0.010],
  [0.082, 0.030],
  [0.130, 0.066],
  [0.186, 0.118],
  [0.246, 0.185],
  [0.306, 0.268],
  [0.360, 0.362],
  [0.404, 0.462],
  [0.436, 0.560],
  [0.452, 0.650],
  [0.450, 0.730],
  [0.430, 0.805],
  [0.390, 0.872],
  [0.322, 0.926],
  [0.230, 0.968],
  [0.120, 0.991],
  [0.000, 1.000],
];

export const KERNEL_LENGTH = 0.2;

export function createKernelGeometry() {
  const pts = KERNEL_PROFILE.map(
    ([r, y]) => new THREE.Vector2(r * 0.86, y) // slightly narrower than deep
  );

  let geo = new THREE.LatheGeometry(pts, 56);
  geo.scale(1, 1, 0.64); // kernels are flattened front-to-back
  geo.center();

  const pos = geo.attributes.position;
  const v = new THREE.Vector3();
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);

    // organic surface irregularity (two octaves: dents + waxy grain)
    const n = noise.noise(v.x * 7.5 + 4.2, v.y * 7.5 + 1.7, v.z * 7.5 + 9.3);
    const n2 = noise.noise(v.x * 19 - 2.7, v.y * 19 + 6.1, v.z * 19 - 4.4);
    v.multiplyScalar(1 + n * 0.034 + n2 * 0.012);

    // concave germ face on +Z, strongest just below the middle
    const front = THREE.MathUtils.smoothstep(v.z, 0.015, 0.13);
    const band = Math.exp(-Math.pow((v.y - 0.10) / 0.30, 2));
    v.z -= front * band * 0.085;

    // the little sprout dimple at the very top
    const top = THREE.MathUtils.smoothstep(v.y, 0.30, 0.50);
    v.y -= top * 0.03 * Math.exp(-(v.x * v.x + v.z * v.z) / 0.02);

    pos.setXYZ(i, v.x, v.y, v.z);
  }

  const s = KERNEL_LENGTH;
  geo.scale(s, s, s);

  geo.deleteAttribute('uv');
  geo.deleteAttribute('normal');
  geo = mergeVertices(geo, 1e-5);
  applySphericalUVs(geo);
  geo.computeVertexNormals();

  return geo;
}

/* ------------------------------------------------------------------ *
 * Popcorn
 * A cluster of noise-deformed lobes. Real popcorn is not one sphere:
 * it is a bunch of crumpled, semi-translucent puffs fused together.
 * ------------------------------------------------------------------ */

export function createPopcornGeometry(seed = Math.random() * 1000) {
  const noise3 = makeNoise3D(Math.floor(seed) + 1);

  // 5-7 overlapping spheres of different size: the "cloud" of a popped
  // kernel. A single deformed sphere always reads as a ball, however much
  // noise you put on it, because its silhouette stays a sphere.
  const lobeCount = 5 + Math.floor(Math.random() * 3);
  const parts = [];
  const lobes = [];

  for (let i = 0; i < lobeCount; i++) {
    // golden-angle spread over the sphere
    const t = (i + 0.5) / lobeCount;
    const phi = Math.acos(1 - 2 * t);
    const theta = i * 2.3999632;
    const dir = new THREE.Vector3(
      Math.sin(phi) * Math.cos(theta),
      Math.cos(phi),
      Math.sin(phi) * Math.sin(theta)
    );

    const radius = 0.052 + Math.random() * 0.042;
    const dist = 0.05 + Math.random() * 0.032;

    // non-spherical on purpose: squashed and stretched lobes break the
    // "bunch of balls" read
    const g = new THREE.SphereGeometry(1, 24, 16);
    g.scale(
      radius * (0.85 + Math.random() * 0.35),
      radius * (0.68 + Math.random() * 0.42),
      radius * (0.85 + Math.random() * 0.35)
    );
    g.rotateX(Math.random() * 6.28);
    g.rotateY(Math.random() * 6.28);
    g.rotateZ(Math.random() * 6.28);

    const center = dir.clone().multiplyScalar(dist);
    g.translate(center.x, center.y * 0.9, center.z);

    parts.push(g);
    lobes.push({ center, radius });
  }

  const geo = mergeGeometries(parts, false);
  const pos = geo.attributes.position;
  const nrm = geo.attributes.normal;

  // ---- vertex colours: proximity to the seam between lobes ------------
  // Colouring only the buried vertices is invisible — they are hidden
  // inside the crease anyway. Instead tint a band around every seam and
  // fade it out over the exposed petal, so the toasted colour lands on
  // geometry the camera can actually see.
  const CREAM = new THREE.Color(0xfff4dc);
  const TOASTED = new THREE.Color(0x8a430c);
  const SEAM_BAND = 0.022;
  const colors = new Float32Array(pos.count * 3);
  const v = new THREE.Vector3();
  const perLobe = pos.count / lobeCount; // every sphere has the same vert count

  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    const own = Math.min(lobeCount - 1, Math.floor(i / perLobe));

    let near = 0;
    for (let j = 0; j < lobeCount; j++) {
      if (j === own) continue;
      // signed distance to the neighbour's surface, 0 exactly on the seam
      const d = v.distanceTo(lobes[j].center) - lobes[j].radius;
      if (d < SEAM_BAND) {
        near = Math.max(near, 1 - Math.max(d, 0) / SEAM_BAND);
      }
    }

    // break the band up so it does not read as a clean painted ring
    const wobble = noise3(v.x * 26 + 3.3, v.y * 26 - 7.1, v.z * 26 + 1.9);
    const t = Math.min(1, Math.max(0, near + wobble * 0.25));
    const c = CREAM.clone().lerp(TOASTED, t * t * (3 - 2 * t));
    colors[i * 3] = c.r;
    colors[i * 3 + 1] = c.g;
    colors[i * 3 + 2] = c.b;
  }
  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));

  // ---- simplex displacement along the normals -------------------------
  const n = new THREE.Vector3();

  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    n.fromBufferAttribute(nrm, i);

    // frequencies are kept near the mesh resolution: a wavelength shorter
    // than the edge spacing just aliases into jitter
    const big = noise3(v.x * 14, v.y * 14, v.z * 14);
    const med = noise3(v.x * 30 + 11.3, v.y * 30 - 4.1, v.z * 30 + 7.7);
    const fine = noise3(v.x * 50 - 3.3, v.y * 50 + 9.2, v.z * 50 - 1.1);

    // ridged term: where the medium field crosses zero the surface folds
    // inward, and that reads as a crease instead of a bump
    const crease = Math.pow(1 - Math.abs(med), 6);

    v.addScaledVector(n, big * 0.013 + med * 0.006 + fine * 0.0025 - crease * 0.010);
    pos.setXYZ(i, v.x, v.y, v.z);
  }

  geo.computeVertexNormals();
  geo.center();
  geo.computeBoundingSphere();

  const s = 0.175 / geo.boundingSphere.radius;
  geo.scale(s, s, s);
  geo.computeBoundingSphere();

  return geo;
}

/* ------------------------------------------------------------------ *
 * Glass
 * Revolving a closed profile (outer bottom -> outer wall -> rim ->
 * inner wall -> inner floor) gives a real hollow vessel with thickness
 * instead of a single-sided cylinder.
 * ------------------------------------------------------------------ */

const GLASS_PROFILE = [
  [0.000, 0.012],
  [0.200, 0.013],
  [0.390, 0.015],
  [0.510, 0.019],
  [0.570, 0.030],
  [0.596, 0.070],
  [0.604, 0.280],
  [0.608, 1.000],
  [0.604, 1.082],
  [0.588, 1.120],
  [0.570, 1.112],
  [0.562, 1.080],
  [0.558, 0.280],
  [0.552, 0.090],
  [0.520, 0.074],
  [0.390, 0.070],
  [0.200, 0.068],
  [0.000, 0.067],
];

export function createGlassGeometry() {
  const pts = GLASS_PROFILE.map(([r, y]) => new THREE.Vector2(r, y));
  const geo = new THREE.LatheGeometry(pts, 112);
  geo.computeVertexNormals();
  return geo;
}

// collision dimensions, kept in sync with the profile above
export const GLASS_INNER_R = 0.552;
export const GLASS_INNER_FLOOR = 0.072;
export const GLASS_HEIGHT = 1.12;
