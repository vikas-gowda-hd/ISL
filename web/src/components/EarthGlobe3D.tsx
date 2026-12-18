import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { feature } from 'topojson-client';
import type { Topology, GeometryCollection } from 'topojson-specification';
import type { TelemetryPacket, TrackPoint } from '../lib/types';

export type CameraPreset = 'globe' | 'iss' | 'sky';

const EARTH_R = 1.0;
const REAL_EARTH_KM = 6378.137;

function latLonToVec3(latDeg: number, lonDeg: number, radius: number): THREE.Vector3 {
  const phi = THREE.MathUtils.degToRad(90 - latDeg);
  const theta = THREE.MathUtils.degToRad(lonDeg + 180);
  const x = -radius * Math.sin(phi) * Math.cos(theta);
  const z = radius * Math.sin(phi) * Math.sin(theta);
  const y = radius * Math.cos(phi);
  return new THREE.Vector3(x, y, z);
}

/** Approximate subsolar unit vector in the globe's lat/lon coordinate frame from UTC timestamp. */
function sunDirectionFromUtc(isoUtc: string | undefined): THREE.Vector3 {
  const d = isoUtc ? new Date(isoUtc) : new Date();
  const start = Date.UTC(d.getUTCFullYear(), 0, 0);
  const dayOfYear = (d.getTime() - start) / 86400000;
  const declDeg = -23.44 * Math.cos(((2 * Math.PI) / 365) * (dayOfYear + 10));
  const hours = d.getUTCHours() + d.getUTCMinutes() / 60 + d.getUTCSeconds() / 3600;
  const subSolarLon = (12 - hours) * 15;
  return latLonToVec3(declDeg, subSolarLon, 1.0).normalize();
}

function drawWorldTexture(topo: Topology): THREE.CanvasTexture {
  const w = 2048;
  const h = 1024;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d')!;

  // Deep obsidian ocean
  const bg = ctx.createLinearGradient(0, 0, 0, h);
  bg.addColorStop(0, '#07111F');
  bg.addColorStop(0.5, '#081426');
  bg.addColorStop(1, '#07111F');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  // Subtle lat/lon graticule
  ctx.strokeStyle = 'rgba(56, 189, 248, 0.12)';
  ctx.lineWidth = 1;
  for (let lat = -60; lat <= 60; lat += 30) {
    const y = ((90 - lat) / 180) * h;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }
  for (let lon = -180; lon <= 180; lon += 30) {
    const x = ((lon + 180) / 360) * w;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, h);
    ctx.stroke();
  }

  const px = (lon: number) => ((lon + 180) / 360) * w;
  const py = (lat: number) => ((90 - lat) / 180) * h;

  const drawRing = (ring: number[][]) => {
    ring.forEach(([lon, lat], i) => {
      if (i === 0) {
        ctx.moveTo(px(lon), py(lat));
      } else {
        const prev = ring[i - 1][0];
        if (Math.abs(lon - prev) > 180) {
          ctx.moveTo(px(lon), py(lat));
        } else {
          ctx.lineTo(px(lon), py(lat));
        }
      }
    });
  };

  const renderGeo = (obj: unknown, fill: string | null, stroke: string | null, lw: number) => {
    const fc = feature(topo, obj as GeometryCollection);
    const features = 'features' in fc ? fc.features : [fc];
    ctx.beginPath();
    for (const f of features) {
      const g = f.geometry;
      if (!g) continue;
      if (g.type === 'Polygon') {
        g.coordinates.forEach(drawRing);
      } else if (g.type === 'MultiPolygon') {
        g.coordinates.forEach((poly) => poly.forEach(drawRing));
      } else if (g.type === 'LineString') {
        drawRing(g.coordinates);
      } else if (g.type === 'MultiLineString') {
        g.coordinates.forEach(drawRing);
      }
    }
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = lw;
      ctx.stroke();
    }
  };

  if (topo.objects.land) {
    renderGeo(topo.objects.land, '#18304F', '#4CC9F8', 1.25);
  }
  if (topo.objects.countries) {
    renderGeo(topo.objects.countries, null, 'rgba(148, 163, 184, 0.34)', 0.8);
  }
  if (topo.objects.coastlines) {
    renderGeo(topo.objects.coastlines, null, 'rgba(76, 201, 248, 0.68)', 1.15);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

function buildFootprintGeometry(latDeg: number, lonDeg: number, radiusKm: number): THREE.BufferGeometry {
  const ang = radiusKm / REAL_EARTH_KM;
  const center = latLonToVec3(latDeg, lonDeg, 1.0).normalize();
  const ref = Math.abs(center.y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0);
  const t1 = new THREE.Vector3().crossVectors(center, ref).normalize();
  const t2 = new THREE.Vector3().crossVectors(center, t1).normalize();
  const pts: THREE.Vector3[] = [];
  const segs = 64;
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    const p = center
      .clone()
      .multiplyScalar(Math.cos(ang))
      .add(t1.clone().multiplyScalar(Math.sin(ang) * Math.cos(a)))
      .add(t2.clone().multiplyScalar(Math.sin(ang) * Math.sin(a)))
      .multiplyScalar(EARTH_R * 1.006);
    pts.push(p);
  }
  return new THREE.BufferGeometry().setFromPoints(pts);
}

export function EarthGlobe3D({
  telemetry,
  trackSegments,
  station,
  cameraPreset,
}: {
  telemetry: TelemetryPacket | null;
  trackSegments: TrackPoint[][];
  station: { lat: number; lon: number; alt_m: number; name: string };
  cameraPreset: CameraPreset;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef({
    telemetry,
    station,
    cameraPreset,
    yaw: 0,
    pitch: 0.25,
    distance: 2.9,
    dragging: false,
    lastX: 0,
    lastY: 0,
  });

  stateRef.current.telemetry = telemetry;
  stateRef.current.station = station;
  stateRef.current.cameraPreset = cameraPreset;

  const trackGroupRef = useRef<THREE.Group | null>(null);
  const issGroupRef = useRef<THREE.Group | null>(null);
  const footprintRef = useRef<THREE.Line | null>(null);
  const stationGroupRef = useRef<THREE.Group | null>(null);
  const beamRef = useRef<THREE.Line | null>(null);
  const sunUniformRef = useRef<{ value: THREE.Vector3 } | null>(null);

  // Initialize Three.js scene once
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#070B12');

    const camera = new THREE.PerspectiveCamera(42, el.clientWidth / Math.max(1, el.clientHeight), 0.1, 100);
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(el.clientWidth, Math.max(1, el.clientHeight));
    el.innerHTML = '';
    el.appendChild(renderer.domElement);

    // Starfield
    const starPositions: number[] = [];
    for (let i = 0; i < 1200; i++) {
      const u = Math.sin(i * 12.9898) * 43758.5453;
      const v = Math.sin(i * 78.233) * 43758.5453;
      const r1 = u - Math.floor(u);
      const r2 = v - Math.floor(v);
      const theta = r1 * Math.PI * 2;
      const phi = Math.acos(2 * r2 - 1);
      const dist = 28 + (i % 7) * 2.5;
      starPositions.push(
        dist * Math.sin(phi) * Math.cos(theta),
        dist * Math.cos(phi),
        dist * Math.sin(phi) * Math.sin(theta),
      );
    }
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute('position', new THREE.Float32BufferAttribute(starPositions, 3));
    const starMat = new THREE.PointsMaterial({ color: 0xe6edf7, size: 0.08, transparent: true, opacity: 0.55 });
    scene.add(new THREE.Points(starGeo, starMat));

    // Earth with custom day/night terminator shader
    const sunUniform = { value: sunDirectionFromUtc(undefined) };
    sunUniformRef.current = sunUniform;

    const earthGeo = new THREE.SphereGeometry(EARTH_R, 64, 64);
    const earthMat = new THREE.ShaderMaterial({
      uniforms: {
        uMap: { value: null },
        uHasMap: { value: 0.0 },
        uSunDir: sunUniform,
      },
      vertexShader: `
        varying vec2 vUv;
        varying vec3 vNormalWorld;
        void main() {
          vUv = uv;
          vNormalWorld = normalize(mat3(modelMatrix) * normal);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform sampler2D uMap;
        uniform float uHasMap;
        uniform vec3 uSunDir;
        varying vec2 vUv;
        varying vec3 vNormalWorld;
        void main() {
          vec3 baseColor = uHasMap > 0.5 ? texture2D(uMap, vUv).rgb : vec3(0.05, 0.09, 0.16);
          float ndl = dot(normalize(vNormalWorld), normalize(uSunDir));
          float dayFactor = smoothstep(-0.18, 0.22, ndl);
          vec3 nightColor = baseColor * 0.72 + vec3(0.025, 0.045, 0.075);
          vec3 dayColor = baseColor * 1.24 + vec3(0.04, 0.08, 0.13);
          vec3 color = mix(nightColor, dayColor, dayFactor);
          float termBand = exp(-pow(ndl * 7.0, 2.0)) * 0.20;
          color += vec3(0.22, 0.74, 0.97) * termBand;
          gl_FragColor = vec4(color, 1.0);
        }
      `,
    });
    const earthMesh = new THREE.Mesh(earthGeo, earthMat);
    scene.add(earthMesh);

    // Subtle atmospheric Fresnel glow
    const atmoGeo = new THREE.SphereGeometry(EARTH_R * 1.045, 48, 48);
    const atmoMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.BackSide,
      vertexShader: `
        varying vec3 vNormal;
        void main() {
          vNormal = normalize(normalMatrix * normal);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec3 vNormal;
        void main() {
          float intensity = pow(max(0.0, 0.72 - dot(vNormal, vec3(0.0, 0.0, 1.0))), 2.6);
          gl_FragColor = vec4(0.22, 0.74, 0.97, intensity * 0.65);
        }
      `,
    });
    scene.add(new THREE.Mesh(atmoGeo, atmoMat));

    // Dynamic groups
    const trackGroup = new THREE.Group();
    scene.add(trackGroup);
    trackGroupRef.current = trackGroup;

    // ISS marker (tiny solar-panel spacecraft icon + halo)
    const issGroup = new THREE.Group();
    const core = new THREE.Mesh(
      new THREE.SphereGeometry(0.022, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0xe6edf7 }),
    );
    const wings = new THREE.Mesh(
      new THREE.BoxGeometry(0.085, 0.008, 0.022),
      new THREE.MeshBasicMaterial({ color: 0x38bdf8 }),
    );
    const halo = new THREE.Mesh(
      new THREE.SphereGeometry(0.045, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.25 }),
    );
    issGroup.add(wings, core, halo);
    scene.add(issGroup);
    issGroupRef.current = issGroup;

    // Footprint ring
    const footprintLine = new THREE.Line(
      new THREE.BufferGeometry(),
      new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.5 }),
    );
    scene.add(footprintLine);
    footprintRef.current = footprintLine;

    // Ground station beacon
    const stationGroup = new THREE.Group();
    const beacon = new THREE.Mesh(
      new THREE.SphereGeometry(0.018, 12, 12),
      new THREE.MeshBasicMaterial({ color: 0xd4af37 }),
    );
    const beaconHalo = new THREE.Mesh(
      new THREE.SphereGeometry(0.036, 12, 12),
      new THREE.MeshBasicMaterial({ color: 0xd4af37, transparent: true, opacity: 0.25 }),
    );
    stationGroup.add(beacon, beaconHalo);
    scene.add(stationGroup);
    stationGroupRef.current = stationGroup;

    // LOS Lock Beam
    const beamLine = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
      new THREE.LineBasicMaterial({ color: 0x10b981, transparent: true, opacity: 0.9 }),
    );
    beamLine.visible = false;
    scene.add(beamLine);
    beamRef.current = beamLine;

    // Initial view focused over India/Bengaluru
    const initVec = latLonToVec3(16, 76, 1).normalize();
    stateRef.current.yaw = Math.atan2(initVec.x, initVec.z);
    stateRef.current.pitch = Math.asin(initVec.y);

    // Load offline TopoJSON from FastAPI /static/world_110m.json
    let loadedTex: THREE.CanvasTexture | null = null;
    fetch('/static/world_110m.json')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((topo: Topology) => {
        loadedTex = drawWorldTexture(topo);
        earthMat.uniforms.uMap.value = loadedTex;
        earthMat.uniforms.uHasMap.value = 1.0;
      })
      .catch(() => {
        // Fallback dark globe keeps running silently
      });

    // Pointer drag & wheel zoom
    const dom = renderer.domElement;
    const onPointerDown = (e: PointerEvent) => {
      stateRef.current.dragging = true;
      stateRef.current.lastX = e.clientX;
      stateRef.current.lastY = e.clientY;
    };
    const onPointerMove = (e: PointerEvent) => {
      if (!stateRef.current.dragging) return;
      const dx = e.clientX - stateRef.current.lastX;
      const dy = e.clientY - stateRef.current.lastY;
      stateRef.current.lastX = e.clientX;
      stateRef.current.lastY = e.clientY;
      stateRef.current.yaw -= dx * 0.0055;
      stateRef.current.pitch = Math.max(-1.42, Math.min(1.42, stateRef.current.pitch + dy * 0.0055));
    };
    const onPointerUp = () => {
      stateRef.current.dragging = false;
    };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      stateRef.current.distance = Math.max(1.55, Math.min(5.2, stateRef.current.distance + e.deltaY * 0.0014));
    };

    dom.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    dom.addEventListener('wheel', onWheel, { passive: false });

    const resizeObserver = new ResizeObserver(() => {
      const w = el.clientWidth;
      const h = Math.max(1, el.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(el);

    let rafId = 0;
    const targetPos = new THREE.Vector3();
    const lookTarget = new THREE.Vector3(0, 0, 0);

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const st = stateRef.current;

      // Update solar terminator
      if (sunUniformRef.current) {
        sunUniformRef.current.value.copy(sunDirectionFromUtc(st.telemetry?.timestamp_utc));
      }

      // Station beacon placement
      const stationPos = latLonToVec3(st.station.lat, st.station.lon, EARTH_R * 1.008);
      if (stationGroupRef.current) stationGroupRef.current.position.copy(stationPos);

      // ISS marker + footprint + beam
      if (st.telemetry && issGroupRef.current) {
        const issR = EARTH_R * (1 + Math.max(0.02, st.telemetry.alt_km / REAL_EARTH_KM));
        const issPos = latLonToVec3(st.telemetry.lat, st.telemetry.lon, issR);
        issGroupRef.current.position.copy(issPos);
        issGroupRef.current.lookAt(0, 0, 0);

        if (footprintRef.current) {
          footprintRef.current.geometry.dispose();
          footprintRef.current.geometry = buildFootprintGeometry(
            st.telemetry.lat,
            st.telemetry.lon,
            st.telemetry.footprint_radius_km,
          );
        }

        if (beamRef.current) {
          const visible = st.telemetry.station_look.in_line_of_sight;
          beamRef.current.visible = visible;
          if (visible) {
            beamRef.current.geometry.setFromPoints([stationPos, issPos]);
          }
        }
      }

      // Smooth camera presets
      if (st.cameraPreset === 'iss' && st.telemetry && !st.dragging) {
        const v = latLonToVec3(st.telemetry.lat, st.telemetry.lon, 1).normalize();
        const desiredYaw = Math.atan2(v.x, v.z);
        const desiredPitch = Math.asin(v.y);
        stateRef.current.yaw += (desiredYaw - stateRef.current.yaw) * 0.06;
        stateRef.current.pitch += (desiredPitch - stateRef.current.pitch) * 0.06;
        stateRef.current.distance += (2.15 - stateRef.current.distance) * 0.06;
        lookTarget.lerp(new THREE.Vector3(0, 0, 0), 0.1);
      } else if (st.cameraPreset === 'sky' && !st.dragging) {
        const v = latLonToVec3(st.station.lat, st.station.lon, 1).normalize();
        const desiredYaw = Math.atan2(v.x, v.z);
        const desiredPitch = Math.asin(v.y);
        stateRef.current.yaw += (desiredYaw - stateRef.current.yaw) * 0.06;
        stateRef.current.pitch += (desiredPitch - stateRef.current.pitch) * 0.06;
        stateRef.current.distance += (1.72 - stateRef.current.distance) * 0.06;
        lookTarget.lerp(stationPos.clone().multiplyScalar(0.35), 0.08);
      } else {
        lookTarget.lerp(new THREE.Vector3(0, 0, 0), 0.1);
      }

      targetPos.set(
        stateRef.current.distance * Math.cos(stateRef.current.pitch) * Math.sin(stateRef.current.yaw),
        stateRef.current.distance * Math.sin(stateRef.current.pitch),
        stateRef.current.distance * Math.cos(stateRef.current.pitch) * Math.cos(stateRef.current.yaw),
      );
      camera.position.lerp(targetPos, 0.22);
      camera.lookAt(lookTarget);

      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      resizeObserver.disconnect();
      dom.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      dom.removeEventListener('wheel', onWheel);
      if (loadedTex) loadedTex.dispose();
      earthGeo.dispose();
      earthMat.dispose();
      atmoGeo.dispose();
      atmoMat.dispose();
      starGeo.dispose();
      starMat.dispose();
      renderer.dispose();
    };
  }, []);

  // Update 3D orbital track segments whenever API track updates
  useEffect(() => {
    const group = trackGroupRef.current;
    if (!group) return;
    while (group.children.length > 0) {
      const child = group.children[0] as THREE.Line;
      child.geometry?.dispose();
      (child.material as THREE.Material)?.dispose();
      group.remove(child);
    }

    for (const seg of trackSegments) {
      if (seg.length < 2) continue;
      const pts = seg.map((pt) => {
        const r = EARTH_R * (1 + Math.max(0.02, pt.alt_km / REAL_EARTH_KM));
        return latLonToVec3(pt.lat, pt.lon, r);
      });
      const geo = new THREE.BufferGeometry().setFromPoints(pts);
      const mat = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.85 });
      group.add(new THREE.Line(geo, mat));
    }
  }, [trackSegments]);

  return (
    <div
      ref={containerRef}
      className="w-full h-full cursor-grab active:cursor-grabbing"
      aria-label="Interactive 3D Earth and ISS Orbital Viewport"
    />
  );
}
