/* The star layer both views draw their stories with: one THREE.Points for every story, so a corpus of
   thousands is one draw call. A star is a crisp core in the kind's colour with a soft glow around it;
   its size is in world units, attenuated by distance and clamped on screen, and it fades out just in
   front of the camera so nothing bursts into the face of a reader flying through.
   NHI.stars(THREE, n) returns { points, set(i, x, y, z), look(i, color, size, alpha, glow), flush(),
   resize(heightPx, pixelRatio, fovDeg), fog(density), near(distance) }: write any number of stars with
   set and look, then flush once a frame; only the arrays that were written are sent to the GPU. */
(function () {
  "use strict";
  const NHI = window.NHI = window.NHI || {};

  NHI.stars = function (THREE, n) {
    const pos = new Float32Array(n * 3), col = new Float32Array(n * 3), look3 = new Float32Array(n * 3);   // look3: size, alpha, glow
    const geo = new THREE.BufferGeometry();
    const attr = (name, arr) => { const a = new THREE.BufferAttribute(arr, 3); a.setUsage(THREE.DynamicDrawUsage); geo.setAttribute(name, a); return a; };
    const aPos = attr("position", pos), aCol = attr("color", col), aLook = attr("look", look3);
    const uniforms = { uScale: { value: 1 }, uMax: { value: 220 }, uMin: { value: 1.6 }, uFog: { value: 0 }, uNear: { value: 1.5 } };
    const mat = new THREE.ShaderMaterial({
      uniforms,
      vertexShader: `
        attribute vec3 color; attribute vec3 look;
        uniform float uScale; uniform float uMax; uniform float uMin; uniform float uFog; uniform float uNear;
        varying vec3 vCol; varying float vA; varying float vGlow;
        void main() {
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          float d = max(0.001, -mv.z);
          float px = look.x * uScale / d;
          float fog = exp(-uFog * uFog * d * d);
          // a star smaller than the floor keeps the floor's size and gives up brightness instead, so it never flickers
          float thin = min(1.0, px / uMin);
          vCol = color; vGlow = look.z;
          vA = look.y * fog * thin * smoothstep(uNear * 0.4, uNear * 1.6, d);
          gl_Position = projectionMatrix * mv;
          gl_PointSize = (vA < 0.004) ? 0.0 : clamp(px, uMin, uMax) * 3.0;
        }`,
      // the sprite is three times the star's own size: the core fills the middle third, the glow the rest
      fragmentShader: `
        varying vec3 vCol; varying float vA; varying float vGlow;
        void main() {
          float r = length(gl_PointCoord - 0.5) * 2.0;
          if (r > 1.0) discard;
          float core = 1.0 - smoothstep(0.24, 0.34, r);
          float halo = pow(1.0 - r, 2.6) * vGlow;
          vec3 own = linearToOutputTexel(vec4(vCol, 1.0)).rgb;   // to the screen's space before the premultiply
          vec3 c = mix(own, vec3(1.0), 0.28 * (1.0 - smoothstep(0.0, 0.26, r)));
          gl_FragColor = vec4((c * core + own * halo * (1.0 - core)) * vA, core * vA);
        }`,
      transparent: true, depthWrite: false,
      blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const points = new THREE.Points(geo, mat);
    points.frustumCulled = false;   // the stars move with the view's own layout; the shader drops the ones out of sight
    let posDirty = false, lookDirty = false;

    return {
      points,
      set(i, x, y, z) { const k = i * 3; pos[k] = x; pos[k + 1] = y; pos[k + 2] = z; posDirty = true; },
      look(i, color, size, alpha, glow) {
        const k = i * 3;
        col[k] = color.r; col[k + 1] = color.g; col[k + 2] = color.b;
        look3[k] = size; look3[k + 1] = alpha; look3[k + 2] = glow;
        lookDirty = true;
      },
      flush() {
        if (posDirty) { aPos.needsUpdate = true; posDirty = false; }
        if (lookDirty) { aCol.needsUpdate = aLook.needsUpdate = true; lookDirty = false; }
      },
      resize(heightPx, pixelRatio, fovDeg) {
        uniforms.uScale.value = heightPx * pixelRatio / (2 * Math.tan(fovDeg * Math.PI / 360));
        uniforms.uMin.value = 1.1 * pixelRatio; uniforms.uMax.value = 70 * pixelRatio;
      },
      fog(density) { uniforms.uFog.value = density; },
      near(distance) { uniforms.uNear.value = distance; },
    };
  };
})();
