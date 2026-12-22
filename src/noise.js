/**
 * 3D simplex noise (Gustavson's algorithm), seeded, no dependencies.
 *
 * Three ships ImprovedNoise (classic Perlin) but not simplex, and the
 * popcorn generator asks for simplex specifically: it has no directional
 * lattice, so displaced blobs do not show grid-aligned ridges.
 */

const F3 = 1 / 3;
const G3 = 1 / 6;

// 12 gradient vectors, the classic table
const GRAD3 = new Float32Array([
  1, 1, 0, -1, 1, 0, 1, -1, 0, -1, -1, 0,
  1, 0, 1, -1, 0, 1, 1, 0, -1, -1, 0, -1,
  0, 1, 1, 0, -1, 1, 0, 1, -1, 0, -1, -1,
]);

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function makeNoise3D(seed = 1) {
  const rnd = mulberry32(seed);

  const p = new Uint8Array(256);
  for (let i = 0; i < 256; i++) p[i] = i;
  for (let i = 255; i > 0; i--) {
    const j = Math.floor(rnd() * (i + 1));
    const tmp = p[i];
    p[i] = p[j];
    p[j] = tmp;
  }

  const perm = new Uint8Array(512);
  const perm12 = new Uint8Array(512);
  for (let i = 0; i < 512; i++) {
    perm[i] = p[i & 255];
    perm12[i] = perm[i] % 12;
  }

  return function noise3(x, y, z) {
    const s = (x + y + z) * F3;
    const i = Math.floor(x + s);
    const j = Math.floor(y + s);
    const k = Math.floor(z + s);

    const t = (i + j + k) * G3;
    const x0 = x - (i - t);
    const y0 = y - (j - t);
    const z0 = z - (k - t);

    let i1, j1, k1, i2, j2, k2;
    if (x0 >= y0) {
      if (y0 >= z0) {
        i1 = 1; j1 = 0; k1 = 0; i2 = 1; j2 = 1; k2 = 0;
      } else if (x0 >= z0) {
        i1 = 1; j1 = 0; k1 = 0; i2 = 1; j2 = 0; k2 = 1;
      } else {
        i1 = 0; j1 = 0; k1 = 1; i2 = 1; j2 = 0; k2 = 1;
      }
    } else if (y0 < z0) {
      i1 = 0; j1 = 0; k1 = 1; i2 = 0; j2 = 1; k2 = 1;
    } else if (x0 < z0) {
      i1 = 0; j1 = 1; k1 = 0; i2 = 0; j2 = 1; k2 = 1;
    } else {
      i1 = 0; j1 = 1; k1 = 0; i2 = 1; j2 = 1; k2 = 0;
    }

    const x1 = x0 - i1 + G3;
    const y1 = y0 - j1 + G3;
    const z1 = z0 - k1 + G3;
    const x2 = x0 - i2 + 2 * G3;
    const y2 = y0 - j2 + 2 * G3;
    const z2 = z0 - k2 + 2 * G3;
    const x3 = x0 - 1 + 3 * G3;
    const y3 = y0 - 1 + 3 * G3;
    const z3 = z0 - 1 + 3 * G3;

    const ii = i & 255;
    const jj = j & 255;
    const kk = k & 255;

    const g0 = perm12[ii + perm[jj + perm[kk]]] * 3;
    const g1 = perm12[ii + i1 + perm[jj + j1 + perm[kk + k1]]] * 3;
    const g2 = perm12[ii + i2 + perm[jj + j2 + perm[kk + k2]]] * 3;
    const g3 = perm12[ii + 1 + perm[jj + 1 + perm[kk + 1]]] * 3;

    let n0 = 0.6 - x0 * x0 - y0 * y0 - z0 * z0;
    let n1 = 0.6 - x1 * x1 - y1 * y1 - z1 * z1;
    let n2 = 0.6 - x2 * x2 - y2 * y2 - z2 * z2;
    let n3 = 0.6 - x3 * x3 - y3 * y3 - z3 * z3;

    let sum = 0;
    if (n0 > 0) {
      n0 *= n0;
      sum += n0 * n0 * (GRAD3[g0] * x0 + GRAD3[g0 + 1] * y0 + GRAD3[g0 + 2] * z0);
    }
    if (n1 > 0) {
      n1 *= n1;
      sum += n1 * n1 * (GRAD3[g1] * x1 + GRAD3[g1 + 1] * y1 + GRAD3[g1 + 2] * z1);
    }
    if (n2 > 0) {
      n2 *= n2;
      sum += n2 * n2 * (GRAD3[g2] * x2 + GRAD3[g2 + 1] * y2 + GRAD3[g2 + 2] * z2);
    }
    if (n3 > 0) {
      n3 *= n3;
      sum += n3 * n3 * (GRAD3[g3] * x3 + GRAD3[g3 + 1] * y3 + GRAD3[g3 + 2] * z3);
    }
    // scale to roughly [-1, 1]
    return 32 * sum;
  };
}
