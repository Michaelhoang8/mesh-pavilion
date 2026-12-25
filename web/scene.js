import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

export class MeshScene {
  constructor(canvas, onFace) {
    this.canvas = canvas;
    this.renderer = new T.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
    });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.setClearColor(0xeceeff);
    this.renderer.localClippingEnabled = true;
    this.renderer.outputColorSpace = T.SRGBColorSpace;
    this.scene = new T.Scene();
    this.camera = new T.OrthographicCamera(-100, 100, 100, -100, 0.01, 1000000);
    this.camera.up.set(0, 0, 1);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = false;
    this.controls.addEventListener("change", () => this.render());
    this.scene.add(new T.AmbientLight(0xffffff, 1.5));
    for (const [color, intensity, position] of [
      [0xffffff, 2.6, [80, -90, 180]],
      [0xffd9b0, 1, [-90, 70, 110]],
      [0xd8d0ff, 1, [60, 120, 45]],
    ]) {
      const light = new T.DirectionalLight(color, intensity);
      light.position.set(...position);
      this.scene.add(light);
    }
    this.group = new T.Group();
    this.scene.add(this.group);
    this.center = new T.Vector3();
    this.radius = 100;
    this.clip = false;
    this.showWire = false;
    this.showPlane = true;
    this.raycaster = new T.Raycaster();
    let down;
    canvas.addEventListener("pointerdown", (e) => {
      down = [e.clientX, e.clientY];
    });
    canvas.addEventListener("pointerup", (e) => {
      if (
        !this.surface ||
        !down ||
        Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4
      )
        return;
      const box = canvas.getBoundingClientRect();
      this.raycaster.setFromCamera(
        new T.Vector2(
          ((e.clientX - box.left) / box.width) * 2 - 1,
          (-(e.clientY - box.top) / box.height) * 2 + 1,
        ),
        this.camera,
      );
      const hit = this.raycaster
        .intersectObject(this.surface)
        .find(
          (x) => !this.clip || this.clipPlane.distanceToPoint(x.point) >= 0,
        );
      if (hit) onFace(hit.faceIndex);
    });
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(canvas.parentElement);
    this.resize();
  }
  disposeGroup() {
    this.group.traverse((x) => {
      x.geometry?.dispose();
      if (x.material)
        for (const m of Array.isArray(x.material) ? x.material : [x.material])
          m.dispose();
    });
    this.group.clear();
  }
  setModel(model, report, reset = true) {
    this.disposeGroup();
    this.model = model;
    this.report = report;
    const flipped = new Set(report.result.applied_flips),
      positions = [];
    model.mesh.faces.forEach((f, i) => {
      const face = flipped.has(i) ? [f[0], f[2], f[1]] : f;
      for (const x of face) positions.push(...model.mesh.vertices[x]);
    });
    const geometry = new T.BufferGeometry();
    geometry.setAttribute(
      "position",
      new T.Float32BufferAttribute(positions, 3),
    );
    geometry.computeVertexNormals();
    geometry.computeBoundingBox();
    geometry.boundingBox.getCenter(this.center);
    const size = geometry.boundingBox.getSize(new T.Vector3());
    this.radius = Math.max(size.length() * 0.55, 1);
    // Rainbow thread, like the print page: pink at the bottom, yellow at the top.
    const [low, middle, high] = [0xff2e88, 0xff7a1a, 0xffd428].map(
        (c) => new T.Color(c),
      ),
      { min, max } = geometry.boundingBox,
      colours = [],
      tint = new T.Color();
    for (let i = 2; i < positions.length; i += 3) {
      const t = (positions[i] - min.z) / (max.z - min.z || 1);
      if (t < 0.5) tint.lerpColors(low, middle, t * 2);
      else tint.lerpColors(middle, high, t * 2 - 1);
      colours.push(tint.r, tint.g, tint.b);
    }
    geometry.setAttribute("color", new T.Float32BufferAttribute(colours, 3));
    const material = new T.MeshStandardMaterial({
      vertexColors: true,
      metalness: 0,
      roughness: 0.75,
      side: T.DoubleSide,
      flatShading: true,
    });
    this.surface = new T.Mesh(geometry, material);
    this.group.add(this.surface);
    this.wire = new T.LineSegments(
      new T.WireframeGeometry(geometry),
      new T.LineBasicMaterial({
        color: 0x231a4c,
        transparent: true,
        opacity: 0.55,
      }),
    );
    this.group.add(this.wire);
    this.edges = new T.LineSegments(
      new T.EdgesGeometry(geometry, 32),
      new T.LineBasicMaterial({
        color: 0x231a4c,
        transparent: true,
        opacity: 0.55,
      }),
    );
    this.group.add(this.edges);
    const grid = new T.GridHelper(this.radius * 3, 24, 0xaab2f5, 0xc3c9ff);
    grid.rotation.x = Math.PI / 2;
    grid.position.set(
      this.center.x,
      this.center.y,
      geometry.boundingBox.min.z - this.radius * 0.008,
    );
    this.group.add(grid);
    const s = report.result.section,
      n = new T.Vector3(...s.normal);
    this.clipPlane = new T.Plane(n.clone().negate(), s.offset);
    const planeGeometry = new T.PlaneGeometry(
      this.radius * 2.2,
      this.radius * 2.2,
    );
    this.planeMesh = new T.Mesh(
      planeGeometry,
      new T.MeshBasicMaterial({
        color: 0x6a4be0,
        transparent: true,
        opacity: 0.16,
        side: T.DoubleSide,
        depthWrite: false,
      }),
    );
    const centerOnPlane = this.center
      .clone()
      .addScaledVector(n, s.offset - n.dot(this.center));
    this.planeMesh.position.copy(centerOnPlane);
    this.planeMesh.quaternion.setFromUnitVectors(new T.Vector3(0, 0, 1), n);
    this.group.add(this.planeMesh);
    this.planeOutline = new T.LineSegments(
      new T.EdgesGeometry(planeGeometry),
      new T.LineBasicMaterial({
        color: 0x6a4be0,
        transparent: true,
        opacity: 0.45,
      }),
    );
    this.planeOutline.position.copy(centerOnPlane);
    this.planeOutline.quaternion.copy(this.planeMesh.quaternion);
    this.group.add(this.planeOutline);
    const segmentPositions = [];
    for (const seg of s.segments)
      for (const id of seg.nodes) segmentPositions.push(...s.nodes[id].point);
    const lines = new T.BufferGeometry();
    lines.setAttribute(
      "position",
      new T.Float32BufferAttribute(segmentPositions, 3),
    );
    this.sectionLines = new T.LineSegments(
      lines,
      new T.LineBasicMaterial({ color: 0x231a4c, depthTest: false }),
    );
    this.sectionLines.renderOrder = 10;
    this.group.add(this.sectionLines);
    this.selection = new T.Mesh(
      new T.BufferGeometry(),
      new T.MeshBasicMaterial({
        color: 0x19d3bd,
        side: T.DoubleSide,
        transparent: true,
        opacity: 0.85,
        depthTest: false,
      }),
    );
    this.selection.renderOrder = 20;
    this.group.add(this.selection);
    this.applyDisplay();
    if (reset) this.view("iso");
    else this.render();
  }
  selectFace(index) {
    if (!this.model) return;
    this.selection.geometry.dispose();
    const points = this.model.mesh.faces[index].flatMap(
      (i) => this.model.mesh.vertices[i],
    );
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(points, 3));
    this.selection.geometry = g;
    this.render();
  }
  clearSelection() {
    if (this.selection) {
      this.selection.geometry.dispose();
      this.selection.geometry = new T.BufferGeometry();
      this.render();
    }
  }
  applyDisplay() {
    if (!this.surface) return;
    for (const o of [this.surface, this.wire, this.edges])
      o.material.clippingPlanes = this.clip ? [this.clipPlane] : [];
    this.wire.visible = this.showWire;
    this.planeMesh.visible = this.showPlane;
    this.planeOutline.visible = this.showPlane;
    this.render();
  }
  view(name) {
    const vectors = {
      iso: [1.15, -1.45, 1.25],
      top: [0, 0, 2],
      front: [0, -2, 0.0001],
    };
    this.viewName = name;
    const d = new T.Vector3(...vectors[name])
      .normalize()
      .multiplyScalar(this.radius * 3);
    this.camera.position.copy(this.center).add(d);
    this.controls.target.copy(this.center);
    this.camera.zoom = 1;
    this.resize();
    this.controls.update();
    this.render();
  }
  resize() {
    const { width, height } = this.canvas.parentElement.getBoundingClientRect();
    if (!width || !height) return;
    this.renderer.setSize(width, height, false);
    const ratio = width / height,
      half = this.radius * 0.58;
    this.camera.left = -half * ratio;
    this.camera.right = half * ratio;
    this.camera.top = half;
    this.camera.bottom = -half;
    this.camera.far = this.radius * 20;
    this.camera.updateProjectionMatrix();
    this.render();
  }
  render() {
    this.renderer.render(this.scene, this.camera);
  }
}
