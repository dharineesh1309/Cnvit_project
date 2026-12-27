// The two glass keys behind every screen: one login laid over another. Where they overlap, amber shows one person.
// Drawn in one small WebGL2 shader, only while something moves. Without WebGL the page keeps its plain background.
import { useEffect, useRef } from "react";

export interface Pose {
  /** 1 is two separate keys, 0 is one key laid exactly over the other. */
  gap: number;
  /** How far the two lean apart, like keys on one ring. */
  lean?: number;
  /** 1 turns the overlap red: a broken rule. */
  alarm?: number;
  /** Follow the scroll: the keys close as you leave the first screen. */
  scroll?: boolean;
  /** Smaller and higher, for screens that lead with text. */
  small?: boolean;
}
let target: Pose = { gap: 1 };
let wake = () => {};
export function pose(p: Pose) { target = p; wake(); }

const VERT = `#version 300 es
in vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }`;

const FRAG = `#version 300 es
precision highp float;
uniform vec2 res, at; uniform float size, alarm, joined; uniform int fine;
uniform mat3 ra, rb; uniform vec3 pa, pb;
out vec4 color;

float smin(float a, float b, float k) { float h = max(k - abs(a - b), 0.) / k; return min(a, b) - h * h * k * .25; }
float box(vec2 p, vec2 b) { vec2 d = abs(p) - b; return length(max(d, 0.)) + min(max(d.x, d.y), 0.); }
// a slim key with polished, rounded edges
float key(vec3 p, float bit) {
  p.y += .04;
  float d = abs(length(p.xy - vec2(0., .8)) - .335) - .068;
  d = smin(d, box(p.xy - vec2(0., -.26), vec2(.066, .76)), .07);
  d = smin(d, box(p.xy - vec2(0., .37), vec2(.12, .022)), .03);
  d = smin(d, box(p.xy - vec2(.15, -.6), vec2(.12 + .05 * bit, .036)), .035);
  d = smin(d, box(p.xy - vec2(.15, -.77), vec2(.075, .036)), .035);
  d = smin(d, box(p.xy - vec2(.15, -.94), vec2(.17 - .05 * bit, .04)), .035);
  vec2 w = vec2(d + .05, abs(p.z) - .03);
  return min(max(w.x, w.y), 0.) + length(max(w, 0.)) - .062;
}
vec2 two(vec3 p) { return vec2(key(ra * (p - pa), 0.), key(rb * (p - pb), 1.)); }
float map(vec3 p) { vec2 d = two(p); return smin(d.x, d.y, .025); }
vec3 normal(vec3 p) {
  vec3 n = vec3(0.);
  for (int i = 0; i < 4; i++) { // a loop, so the driver builds the key once instead of four times
    vec3 e = 2. * vec3(((i + 3) >> 1) & 1, (i >> 1) & 1, i & 1) - 1.;
    n += e * map(p + e * .0025);
  }
  return normalize(n);
}
float lamp(vec2 p, vec2 c, vec2 b, float soft) { return 1. - smoothstep(-soft, soft, box(p - c, b)); }
// a dark studio: tall cool windows with black between them, so every bevel gets a crisp line of light
vec3 room(vec3 d) {
  vec3 c = mix(vec3(.008, .006, .003), vec3(.10, .065, .022), smoothstep(-.6, 1., d.y));
  vec2 q = d.xy / (abs(d.z) + .5);
  c += vec3(.9, .97, 1.) * 2.6 * lamp(q, vec2(-.82, .55), vec2(.1, .8), .015) * (.35 + .65 * smoothstep(-.4, 1.2, q.y));
  c += vec3(.9, .97, 1.) * .7 * lamp(q, vec2(-.5, .6), vec2(.02, .7), .008);
  c += vec3(.75, .9, 1.) * 1.1 * lamp(q, vec2(.95, .35), vec2(.05, .7), .012);
  c += vec3(1., .78, .46) * .8 * lamp(q, vec2(1.25, -.1), vec2(.08, .5), .03);
  c += vec3(.3, .6, 1.) * .55 * lamp(q, vec2(.1, -1.15), vec2(.8, .06), .04);
  return c;
}
float near; // how close the last ray came to a key
vec4 shade(vec2 frag) {
  near = 9.;
  vec2 uv = ((frag * 2. - res) / res.y - at) / size;
  if (dot(uv, uv) > 4.2) return vec4(0.);
  vec3 ro = vec3(0., 0., 7.), rd = normalize(vec3(uv, -7.));
  float t = 5.6, d = 1.;
  for (int i = 0; i < 52; i++) {
    d = map(ro + rd * t);
    near = min(near, d);
    if (d < .0015 || t > 8.6) break;
    t += d * .92;
  }
  if (t > 8.6 || d > .02) return vec4(0.);
  vec3 p = ro + rd * t, n = normal(p);
  n = normalize(n + vec3(p.x * .14, p.y * .1, 0.) * smoothstep(.8, 1., abs(n.z))); // very slightly domed, so light slides across the faces
  float face = clamp(dot(-rd, n), 0., 1.), fres = .06 + .94 * pow(1. - face, 4.5);
  vec3 mirror = room(reflect(rd, n));
  // through the glass
  vec3 dir = refract(rd, n, 1. / 1.46), q = p - n * .012;
  float len = 0., both = 0., deep = map(q);
  for (int i = 0; i < 12; i++) { vec2 k = two(p + rd * (.008 + .016 * float(i))); both += smoothstep(.004, -.03, max(k.x, k.y)); }
  for (int i = 0; i < 26; i++) {
    float s = max(-deep, .005);
    len += s; q += dir * s; deep = map(q);
    if (deep > -.001 && i > 1) break;
  }
  vec3 m = -normal(q);
  vec3 light;
  for (int i = 0; i < 3; i++) {
    vec3 o = refract(dir, m, 1.43 + .035 * float(i));
    if (dot(o, o) < .1) o = reflect(dir, m);
    light[i] = room(o)[i];
  }
  float rim = pow(1. - face, 2.);
  light *= exp(-len * vec3(.3, .65, 1.5));
  light += mix(vec3(.46, .30, .10), vec3(.33, .20, .05), joined) * (.1 + .55 * smoothstep(-1.1, 1.3, p.y - p.x * .8)) + vec3(1., .76, .36) * rim * mix(1.6, 1.15, joined);
  // where the two are one: polished gold, or ruby for a broken rule. Its light runs down into the clear glass
  float glow = 1. - exp(-both * .7);
  vec3 bounce = reflect(rd, n);
  float shine = clamp(.5 + .5 * n.y - .42 * n.x, 0., 1.);
  shine = .1 + .5 * shine * shine + .22 * smoothstep(-.15, .1, bounce.y) * smoothstep(.55, .2, bounce.y) + dot(mirror, vec3(.3)) * .75;
  shine += pow(max(dot(n, normalize(vec3(-.42, .6, .68))), 0.), 40.) * .7;
  vec3 t0 = mix(vec3(.1, .04, .008), vec3(.07, .0, .012), alarm), t1 = mix(vec3(.62, .33, .075), vec3(.5, .0, .04), alarm);
  vec3 t2 = mix(vec3(1.25, .82, .33), vec3(1.15, .06, .13), alarm), t3 = mix(vec3(2.2, 1.9, 1.35), vec3(2., .9, .85), alarm);
  vec3 lit = mix(mix(mix(t0, t1, smoothstep(0., .3, shine)), t2, smoothstep(.25, .68, shine)), t3, smoothstep(.66, 1.15, shine));
  float down = max(.52 - max((ra * (p - pa)).y, (rb * (p - pb)).y), 0.);
  float spill = joined * exp(-down * 2.9);
  light = mix(light, light * vec3(1., .62, .34) + t2 * (.1 + .42 * rim), spill * .85);
  light = mix(light, lit, glow);
  vec3 pale = mix(vec3(1., .86, .58), vec3(1., .5, .46), alarm);
  vec3 c = mix(light, mirror * mix(vec3(1.), pale, glow), fres) + mirror * mix(.4, .26, max(glow, joined));
  c = 1. - exp(-c * 1.45);
  float a = clamp(mix(.28, .5, joined) + fres * .5 + glow * .5 + dot(c, vec3(.3)), 0., 1.);
  a *= smoothstep(.02, .0, d);
  return vec4(c * a, a);
}
void main() {
  vec4 c = vec4(0.);
  for (int i = 0; i < fine; i++) {
    c += shade(gl_FragCoord.xy + (fine == 1 ? vec2(0.) : vec2(float(i & 1), float((i >> 1) ^ (fine == 2 ? i : 0))) * .5 - .25));
    if (near > .03) break; // empty background: one look is enough
  }
  color = c / float(fine);
}`;

type Mat = number[];
const mul = (a: Mat, b: Mat) => a.map((_, i) => [0, 1, 2].reduce((s, k) => s + a[Math.floor(i / 3) * 3 + k] * b[k * 3 + (i % 3)], 0));
/** World to key, rows first. GLSL reads columns first, so this is passed transposed. */
function turn(x: number, y: number, z: number): Mat {
  const [cx, sx, cy, sy, cz, sz] = [Math.cos(x), Math.sin(x), Math.cos(y), Math.sin(y), Math.cos(z), Math.sin(z)];
  return mul(mul([cz, sz, 0, -sz, cz, 0, 0, 0, 1], [cy, 0, -sy, 0, 1, 0, sy, 0, cy]), [1, 0, 0, 0, cx, sx, 0, -sx, cx]);
}

export function Glass() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const gl = canvas.getContext("webgl2", { alpha: true, antialias: false, powerPreference: "high-performance" });
    if (!gl) return;
    const program = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]] as const) {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, code);
      gl.compileShader(s);
      gl.attachShader(program, s);
    }
    gl.linkProgram(program);
    // building the shader takes a second or two on a first visit: let the driver do it off to the side, and ask only when it is ready
    const parallel = gl.getExtension("KHR_parallel_shader_compile");
    let stop = () => {}, timer = 0;
    const ready = () => {
      if (parallel && !gl.getProgramParameter(program, parallel.COMPLETION_STATUS_KHR)) timer = window.setTimeout(ready, 60);
      else stop = begin(canvas, gl, program);
    };
    timer = window.setTimeout(ready, 60);
    return () => { window.clearTimeout(timer); stop(); };
  }, []);
  return <canvas ref={ref} className="keys3d" aria-hidden="true" />;
}

function begin(canvas: HTMLCanvasElement, gl: WebGL2RenderingContext, program: WebGLProgram): () => void {
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return () => {}; // an old driver: the plain background stays
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(gl.getAttribLocation(program, "p"));
  gl.vertexAttribPointer(gl.getAttribLocation(program, "p"), 2, gl.FLOAT, false, 0, 0);
  const u = (n: string) => gl.getUniformLocation(program, n);
  const at = u("at"), res = u("res"), size = u("size"), alarm = u("alarm"), fine = u("fine"), ra = u("ra"), rb = u("rb"), pa = u("pa"), pb = u("pb"), joined = u("joined");

  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const now = { gap: 1.6, lean: 1.4, alarm: 0, x: 0, y: 0, tx: 0, ty: 0, size: 0 };
  const pointer = { x: 0, y: 0 };
  // Always the screen's own resolution, so the glass is never stretched. Speed only changes how many looks each pixel gets.
  let looks = 1, most = 4, frame = 0, last = 0, slow = 0, quick = 0, later = 0;
  // no graphics chip: the browser says so. One smaller, still picture is all it can afford
  const software = !document.createElement("canvas").getContext("webgl2", { failIfMajorPerformanceCaveat: true });
  let tooSlow = software;

  const goal = () => {
    const w = canvas.clientWidth || innerWidth, h = canvas.clientHeight || innerHeight, tall = innerWidth <= 900; // the same width where the stylesheet puts the keys above the text
    const gone = Math.min(1, scrollY / (h * 0.8));
    // place the keys in pixels, beside the heading (above it on a phone), so they never sit under text
    const room = Math.min(w, 1400), high = target.small ? (tall ? 124 : 300) : tall ? Math.min(300, h * 0.36) : Math.min(h * 0.76, w * 0.5);
    const cx = target.small ? (w + room) / 2 - (tall ? 100 : 250) : tall ? w / 2 + 6 : w / 2 + room * 0.255;
    const cy = target.small ? (tall ? 162 : 270) : tall ? 96 + high / 2 : h * 0.53;
    return {
      gap: target.scroll ? target.gap * (1 - gone) : target.gap,
      lean: (target.lean ?? 0) * (target.scroll ? 1 - gone : 1),
      alarm: target.alarm ?? 0,
      x: (2 * cx - w) / h, y: 1 - (2 * cy) / h, size: high / h / 1.05,
      tx: pointer.y * 0.22, ty: pointer.x * 0.42,
    };
  };
  const draw = (best: boolean) => {
    const w = canvas.clientWidth || innerWidth, h = canvas.clientHeight || innerHeight; // without the scrollbar, so one drawn dot is one screen dot (it has no size while printing)
    const dpr = Math.min(devicePixelRatio || 1, 2, Math.sqrt((software ? 1_000_000 : 9_000_000) / (w * h)));
    const cw = Math.round(w * dpr), ch = Math.round(h * dpr);
    if (canvas.width !== cw || canvas.height !== ch) { canvas.width = cw; canvas.height = ch; }
    gl.viewport(0, 0, cw, ch);
    const g = now.gap, l = now.lean;
    gl.uniform2f(res, cw, ch);
    gl.uniform2f(at, now.x, now.y);
    gl.uniform1f(size, now.size);
    gl.uniform1f(alarm, now.alarm);
    gl.uniform1f(joined, Math.max(0, 1 - g * 2.5));
    gl.uniform1i(fine, software ? 1 : best ? 4 : looks);
    // both keys hang from the middle of their rings, so with no gap the rings are one ring however far the shafts lean apart
    const hang = turn(0.12 + now.tx, 0.26 + now.ty, -0.4), a = turn(0.12 + now.tx, 0.26 + now.ty - 0.1 * l, -0.4 - 0.36 * l), b = turn(0.12 + now.tx, 0.26 + now.ty + 0.1 * l, -0.4 + 0.72 * l);
    const from = (m: Mat, i: number) => 0.76 * (hang[3 + i] - m[3 + i]);
    gl.uniformMatrix3fv(ra, true, a);
    gl.uniformMatrix3fv(rb, true, b);
    gl.uniform3f(pa, from(a, 0) - 0.52 * g, from(a, 1) + 0.14 * g, from(a, 2) + 0.03 * g);
    gl.uniform3f(pb, from(b, 0) + 0.52 * g, from(b, 1) - 0.14 * g, from(b, 2) - 0.03 * g);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
  const tick = (time: number) => {
    const step = Math.min(64, time - last || 16);
    last = time;
    const to = goal();
    const jump = still.matches || tooSlow;
    const ease = jump ? 1 : 1 - Math.exp(-step / 260);
    let left = 0;
    for (const k of Object.keys(to) as (keyof typeof to)[]) {
      // size and place are set, not animated: only the keys themselves move
      const e = k === "x" || k === "y" || k === "size" ? (now.size ? ease : 1) : ease;
      now[k] += (to[k] - now[k]) * e;
      left = Math.max(left, Math.abs(to[k] - now[k]));
    }
    if (left < 0.002 || jump) {
      frame = 0;
      draw(true); // one careful picture to rest on
      return;
    }
    draw(false);
    if (step > 30) { slow++; quick = 0; } else { slow = Math.max(0, slow - 1); quick++; }
    if (slow > 6) { // fewer looks; if one is still too many, hold still rather than go soft
      if (looks > 1) most = looks /= 2; else tooSlow = true;
      slow = 0;
    } else if (quick > 8 && looks < most) { looks *= 2; quick = 0; }
    frame = requestAnimationFrame(tick);
  };
  const go = () => { if (!frame && !document.hidden) { last = performance.now(); frame = requestAnimationFrame(tick); } };
  wake = go;

  const onScroll = () => {
    const past = scrollY / innerHeight;
    canvas.style.opacity = String(Math.max(0.35, 1 - past * 0.75)); // text panels pass over the keys, so they step back
    window.clearTimeout(later);
    if (target.scroll && past < 1.1) { if (tooSlow) later = window.setTimeout(wake, 150); else wake(); } // a slow device waits for the scroll to stop
  };
  const onPointer = (e: PointerEvent) => {
    if (e.pointerType === "touch") return;
    pointer.x = (e.clientX / innerWidth) * 2 - 1;
    pointer.y = (e.clientY / innerHeight) * 2 - 1;
    if (scrollY < innerHeight * 0.8 && !still.matches && !tooSlow) wake();
    const pane = (e.target as Element).closest?.<HTMLElement>(".glass");
    if (pane) { // the light under the pointer runs along the edge of the pane
      const r = pane.getBoundingClientRect();
      pane.style.setProperty("--lx", `${e.clientX - r.left}px`);
      pane.style.setProperty("--ly", `${e.clientY - r.top}px`);
    }
  };
  addEventListener("scroll", onScroll, { passive: true });
  addEventListener("pointermove", onPointer, { passive: true });
  addEventListener("resize", go);
  document.addEventListener("visibilitychange", go);
  const lost = (e: Event) => { e.preventDefault(); canvas.hidden = true; };
  canvas.addEventListener("webglcontextlost", lost);
  onScroll();
  wake();
  return () => {
    cancelAnimationFrame(frame);
    window.clearTimeout(later);
    frame = 0;
    wake = () => {};
    removeEventListener("scroll", onScroll);
    removeEventListener("pointermove", onPointer);
    removeEventListener("resize", go);
    document.removeEventListener("visibilitychange", go);
    canvas.removeEventListener("webglcontextlost", lost);
  };
}
