// Galatea's body. Two kinds, the same controls:
//   - her own character, drawn here from simple shapes (original, no model file needed);
//   - your VRM character, if ~/.config/galatea/avatar.vrm exists (VRoid Studio makes these).
// Controls: update(dt, t), mouth(0..1), look(x, y) in -1..1, mood("idle"|"thinking"|"happy"|"alert"),
// gesture("nod"|"shake"|"tilt"|"greet").
import * as THREE from "./vendor/three/three.module.js";
import { makeGestures } from "./gestures.js";

const SKIN = 0xf0c9a8, HAIR = 0x4a3428, SWEATER = 0x8cc0a8, IRIS = 0x5e8f7a;

function mat(color, rough = 0.75) {
  return new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: 0 });
}

export function makeCharacter() {
  const root = new THREE.Group();
  // --- body ---------------------------------------------------------------------------
  // one turned profile: neck opening, round shoulders, chest
  const profile = [[0.0, 0.2], [0.42, 0.2], [0.75, 0.12], [1.08, -0.08], [1.28, -0.4], [1.36, -0.8], [1.34, -1.5], [1.28, -2.4], [0.0, -2.4]]
    .map(([r, y]) => new THREE.Vector2(r, y));
  const torso = new THREE.Mesh(new THREE.LatheGeometry(profile, 48), mat(SWEATER, 0.9));
  torso.position.set(0, -1.22, 0);
  torso.scale.set(1, 1, 0.62);
  const collar = new THREE.Mesh(new THREE.TorusGeometry(0.36, 0.09, 12, 32), mat(0x79ad95, 0.9));
  collar.rotation.x = Math.PI / 2;
  collar.position.set(0, -1.06, 0.02);
  collar.scale.set(1, 1, 0.75);
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 0.5, 20), mat(SKIN));
  neck.position.set(0, -0.95, 0);
  root.add(torso, collar, neck);

  // --- head ---------------------------------------------------------------------------
  const head = new THREE.Group();
  head.position.set(0, 0, 0);
  const skull = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 48), mat(SKIN, 0.7));
  skull.scale.set(0.9, 1.04, 0.92);
  head.add(skull);
  for (const s of [-1, 1]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.17, 20, 20), mat(SKIN));
    ear.scale.set(0.6, 1, 0.8);
    ear.position.set(0.88 * s, -0.05, -0.05);
    head.add(ear);
  }
  // hair: a cap, a soft fringe and a fall at the back
  const cap = new THREE.Mesh(new THREE.SphereGeometry(1.04, 48, 32, 0, Math.PI * 2, 0, Math.PI * 0.42), mat(HAIR, 0.95));
  cap.scale.set(0.95, 1.06, 0.98);
  cap.position.y = 0.06;
  cap.rotation.x = 0.22;   // tipped back: the forehead stays free
  head.add(cap);
  for (const [x, y, z, r, sx] of [[-0.45, 0.66, 0.5, 0.3, 1.25], [0.02, 0.76, 0.52, 0.3, 1.35], [0.47, 0.64, 0.48, 0.28, 1.15]]) {
    const lock = new THREE.Mesh(new THREE.SphereGeometry(r, 24, 24), mat(HAIR, 0.95));
    lock.position.set(x, y, z);
    lock.scale.set(sx, 0.55, 0.6);
    lock.rotation.z = -x * 0.6;
    head.add(lock);
  }
  // a short bob: frames the face at the sides, ends above the chin
  const back = new THREE.Mesh(new THREE.CapsuleGeometry(0.8, 0.35, 8, 24), mat(HAIR, 0.95));
  back.position.set(0, 0.08, -0.3);
  back.scale.set(1.14, 1, 0.8);
  head.add(back);

  // eyes: white, iris, pupil, a highlight; eyelids are the eye's own scale
  const eyes = [];
  for (const s of [-1, 1]) {
    const eye = new THREE.Group();
    eye.position.set(0.3 * s, 0.06, 0.845);
    eye.rotation.y = 0.32 * s;   // follow the curve of the face
    const white = new THREE.Mesh(new THREE.SphereGeometry(0.14, 24, 24), mat(0xfbf8f2, 0.4));
    white.scale.set(1, 1.12, 0.38);
    const iris = new THREE.Mesh(new THREE.CircleGeometry(0.088, 32), mat(IRIS, 0.5));
    iris.position.z = 0.054;
    const pupil = new THREE.Mesh(new THREE.CircleGeometry(0.048, 24), mat(0x1c1a18, 0.3));
    pupil.position.z = 0.056;
    const shine = new THREE.Mesh(new THREE.CircleGeometry(0.022, 16), new THREE.MeshBasicMaterial({ color: 0xffffff }));
    shine.position.set(0.03, 0.035, 0.058);
    const look = new THREE.Group();
    look.add(iris, pupil, shine);
    eye.add(white, look);
    eye.userData.look = look;
    head.add(eye);
    eyes.push(eye);
    const brow = new THREE.Mesh(new THREE.CapsuleGeometry(0.03, 0.2, 4, 8), mat(HAIR));
    brow.rotation.z = Math.PI / 2 + 0.12 * s;
    brow.position.set(0.3 * s, 0.3, 0.86);
    brow.userData.base = brow.position.y;
    head.add(brow);
    eye.userData.brow = brow;
    const cheek = new THREE.Mesh(new THREE.CircleGeometry(0.12, 24),
      new THREE.MeshBasicMaterial({ color: 0xe89a8e, transparent: true, opacity: 0.28 }));
    cheek.position.set(0.5 * s, -0.22, 0.76);
    cheek.lookAt(cheek.position.clone().multiplyScalar(2));
    head.add(cheek);
  }
  const nose = new THREE.Mesh(new THREE.SphereGeometry(0.07, 16, 16), mat(0xe8b896));
  nose.position.set(0, -0.12, 0.92);
  head.add(nose);
  // mouth: a smile line and, when speaking, an open mouth
  const smile = new THREE.Mesh(new THREE.TorusGeometry(0.16, 0.022, 8, 24, Math.PI * 0.8), mat(0x9c5b4f, 0.6));
  smile.rotation.z = Math.PI + Math.PI * 0.1;
  smile.position.set(0, -0.36, 0.86);
  const open = new THREE.Mesh(new THREE.CircleGeometry(0.11, 32), mat(0x5a2a26, 0.8));
  open.position.set(0, -0.42, 0.875);
  open.scale.set(1, 0.05, 1);
  head.add(smile, open);
  root.add(head);

  let blinkAt = 2, blink = 0, mouthOpen = 0, gaze = new THREE.Vector2(), target = new THREE.Vector2(), mood = "idle";
  let saccade = 0;
  const jitter = new THREE.Vector2();
  const moves = makeGestures();
  return {
    object: root,
    kind: "own",
    look(x, y) { target.set(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y))); },
    mouth(v) { mouthOpen = v; },
    mood(m) { mood = m; },
    gesture(name) { return moves.play(name); },
    update(dt, t) {
      const g = moves.update(dt);
      // breathing
      const breath = Math.sin(t * 1.3);
      torso.scale.y = 1 + breath * 0.012;
      head.position.y = breath * 0.012;
      // the gaze drifts to the target, with small saccades when idle
      saccade -= dt;
      if (saccade <= 0) {
        saccade = 1.5 + Math.random() * 3;
        jitter.set((Math.random() - 0.5) * 0.25, (Math.random() - 0.5) * 0.15).multiplyScalar(mood === "idle" ? 1 : 0.3);
      }
      const want = mood === "thinking" ? new THREE.Vector2(0.55, 0.6) : target.clone().add(jitter);
      gaze.lerp(want, Math.min(1, dt * 6));
      head.rotation.y = gaze.x * 0.22 + Math.sin(t * 0.37) * 0.04 + g.y;
      head.rotation.x = -gaze.y * 0.12 + Math.sin(t * 0.29) * 0.025 + mouthOpen * 0.04 + g.x;
      head.rotation.z = Math.sin(t * 0.23) * 0.03 + (mood === "thinking" ? 0.08 : 0) + g.z;
      // the neck follows a little, so the head does not turn on a stick
      neck.rotation.set(g.x * 0.3, g.y * 0.3, g.z * 0.3);
      for (const e of eyes) {
        e.userData.look.position.set(gaze.x * 0.035, gaze.y * 0.03, 0);
        const lift = mood === "alert" ? 0.07 : mood === "happy" ? 0.03 : mouthOpen * 0.03;
        e.userData.brow.position.y += (e.userData.brow.userData.base + lift - e.userData.brow.position.y) * Math.min(1, dt * 8);
      }
      // blinking
      blinkAt -= dt;
      if (blinkAt <= 0) { blink = 0.16; blinkAt = 2.5 + Math.random() * 4; }
      blink = Math.max(0, blink - dt);
      const lid = blink > 0 ? Math.abs(Math.cos((blink / 0.16) * Math.PI)) : mood === "happy" ? 0.55 : 1;
      for (const e of eyes) e.scale.y = Math.max(0.08, lid);
      // the mouth
      open.scale.y += (Math.max(0.05, mouthOpen) - open.scale.y) * Math.min(1, dt * 18);
      open.visible = open.scale.y > 0.08;
      smile.scale.setScalar(mood === "happy" ? 1.25 : 1);
    },
  };
}

// Your VRM character (VRoid Studio and many others export this format).
export async function loadVRM(url) {
  const { GLTFLoader } = await import("./vendor/three/addons/loaders/GLTFLoader.js");
  const { VRMLoaderPlugin, VRMUtils } = await import("./vendor/three-vrm.module.min.js");
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));
  const gltf = await loader.loadAsync(url);
  const vrm = gltf.userData.vrm;
  VRMUtils.rotateVRM0(vrm);
  const root = new THREE.Group();
  root.add(vrm.scene);
  // Arms down from the T-pose; face the camera; frame head and shoulders like the drawn character.
  const bone = (n) => vrm.humanoid?.getNormalizedBoneNode(n);
  if (bone("leftUpperArm")) bone("leftUpperArm").rotation.z = 1.2;
  if (bone("rightUpperArm")) bone("rightUpperArm").rotation.z = -1.2;
  const headNode = bone("head");
  const box = new THREE.Box3().setFromObject(vrm.scene);
  const headY = headNode ? headNode.getWorldPosition(new THREE.Vector3()).y : box.max.y * 0.9;
  const scale = 1.9 / Math.max(0.2, box.max.y - headY + 0.25);
  vrm.scene.scale.setScalar(scale);
  vrm.scene.position.y = -headY * scale;
  const lookTarget = new THREE.Object3D();
  root.add(lookTarget);
  if (vrm.lookAt) vrm.lookAt.target = lookTarget;
  let blinkAt = 2, blink = 0, mouthOpen = 0, mood = "idle";
  const target = new THREE.Vector2();
  const expr = (name, v) => vrm.expressionManager?.setValue(name, v);
  const moves = makeGestures();
  return {
    object: root,
    kind: "vrm",
    look(x, y) { target.set(x, y); },
    mouth(v) { mouthOpen = v; },
    mood(m) { mood = m; },
    gesture(name) { return moves.play(name); },
    update(dt, t) {
      const g = moves.update(dt);
      lookTarget.position.set(target.x * 2, target.y * 1.5 + 0.1, 4);
      const spine = bone("spine"), neck = bone("neck"), headBone = bone("head");
      if (spine) spine.rotation.x = Math.sin(t * 1.3) * 0.015;
      if (neck) {
        neck.rotation.y = target.x * 0.25 + Math.sin(t * 0.37) * 0.04 + g.y * 0.5;
        neck.rotation.x = -target.y * 0.12 + g.x * 0.5;
        neck.rotation.z = g.z * 0.5;
      }
      // the rest of the gesture on the head bone (VRM's lookAt moves only the eyes)
      if (headBone) headBone.rotation.set(g.x * 0.5, g.y * 0.5, g.z * 0.5);
      blinkAt -= dt;
      if (blinkAt <= 0) { blink = 0.16; blinkAt = 2.5 + Math.random() * 4; }
      blink = Math.max(0, blink - dt);
      expr("blink", blink > 0 ? Math.sin((blink / 0.16) * Math.PI) : 0);
      expr("aa", mouthOpen);
      expr("happy", mood === "happy" ? 0.6 : 0);
      expr("surprised", mood === "alert" ? 0.35 : 0);
      vrm.update(dt);
    },
  };
}
