/* Material, Licht und Bodenschatten der Lotti in Echtzeit.
 *
 * Seit 12/2026 kommen die Sprites aus Blender (ratslotse-social,
 * studio/blender/portraet.py): weiches Licht aus großen Flächen, Filz auf der
 * Mütze, lackierter Schirm, ein kleiner Schatten unter den Füßen. Diese Datei
 * holt denselben Eindruck in die Szene der Startseite, damit dort nicht eine
 * zweite, härtere Lotti steht. Wer drüben ein Material ändert, zieht es hier
 * nach; die Werte tragen dieselben Namen.
 */
import type * as THREE_NS from "three";

type TH = typeof THREE_NS;
type Werte = THREE_NS.MeshPhysicalMaterialParameters;

const WEISS: Werte = {
  color: "#F7F9FC", roughness: 0.6, metalness: 0,
  sheen: 0.35, sheenRoughness: 0.45, sheenColor: "#FFFFFF",
};
const GEFIEDER: Werte = {
  roughness: 0.66, metalness: 0, sheen: 0.4, sheenRoughness: 0.4, sheenColor: "#FFFFFF",
};
const HORN: Werte = { roughness: 0.38, metalness: 0, clearcoat: 0.25, clearcoatRoughness: 0.2 };
const AUGE: Werte = { roughness: 0.12, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.03 };
const WOLLE: Werte = { roughness: 0.95, metalness: 0, sheen: 0.6, sheenRoughness: 0.5 };

/** Schlüssel sind die Materialnamen aus lib/lotti/modell.js. */
const MATERIAL: Record<string, Werte> = {
  "koerper-weiss": WEISS,
  "kueken-weiss": WEISS,
  "gefieder": GEFIEDER,
  "gefieder-spitze": GEFIEDER,
  "kueken-gefieder": GEFIEDER,
  "muetze-navy": {
    color: "#1A4E86", roughness: 0.72, metalness: 0,
    sheen: 0.5, sheenRoughness: 0.35, sheenColor: "#5C9BE0",
  },
  "muetze-dunkel": {
    color: "#0C2544", roughness: 0.36, metalness: 0, clearcoat: 0.5, clearcoatRoughness: 0.15,
  },
  "gold": { color: "#F2B441", roughness: 0.36, metalness: 0.7 },
  "schnabel": { ...HORN, color: "#FF7A22" },
  "schnabel-dunkel": { ...HORN, color: "#F0641C" },
  "iris": AUGE,
  "pupille": AUGE,
  "kueken-iris": AUGE,
  "kueken-pupille": AUGE,
};

/** Rouge statt Aufkleber: Die Wange läuft zum Rand hin aus. */
function rouge(material: THREE_NS.MeshPhysicalMaterial): void {
  material.color.set("#FF8F66");
  material.transparent = true;
  material.depthWrite = false;
  material.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      "#include <opaque_fragment>",
      `float mitte = clamp(dot(normalize(normal), normalize(vViewPosition)), 0.0, 1.0);
       diffuseColor.a *= 0.8 * smoothstep(0.45, 1.0, mitte);
       #include <opaque_fragment>`,
    );
  };
}

/** Tauscht die einfachen Materialien einer Figur gegen die des Studios. */
export function veredeln(THREE: TH, figur: THREE_NS.Object3D): void {
  const fertig = new Map<THREE_NS.Material, THREE_NS.Material>();
  figur.traverse((o) => {
    const mesh = o as THREE_NS.Mesh;
    if (!mesh.isMesh || Array.isArray(mesh.material)) return;
    if (mesh.name === "muetzen-stern") {
      // Matt und dunkel: Lackiert wie das Hutband spiegelt der Stern das
      // Hauptlicht und verschwindet als grauer Fleck auf dem Gold.
      mesh.material = new THREE.MeshBasicMaterial({ name: "stern", color: "#0A1F33" });
      return;
    }
    const alt = mesh.material as THREE_NS.MeshStandardMaterial;
    let neu = fertig.get(alt);
    if (!neu) {
      const wolle = /^(schal|ohr|weihnachtsmuetze|kueken-schal)/.test(mesh.name);
      const werte = MATERIAL[alt.name] ?? (wolle ? { ...WOLLE, sheenColor: alt.color } : null);
      if (!werte && !alt.name.includes("wange")) return;
      const m = new THREE.MeshPhysicalMaterial({
        name: alt.name, color: alt.color, roughness: alt.roughness, metalness: alt.metalness,
        emissive: alt.emissive, emissiveIntensity: alt.emissiveIntensity,
        transparent: alt.transparent, opacity: alt.opacity, side: alt.side,
        ...werte,
      });
      if (alt.name.includes("wange")) rouge(m);
      alt.dispose();
      neu = m;
      fertig.set(alt, neu);
    }
    mesh.material = neu;
  });
}

/** Ein Studio aus Leuchtflächen als Umgebung: oben links das große warme
 *  Hauptlicht, rechts die kühle Aufhellung, hinten zwei Kantenlichter. Es wird
 *  einmal gerechnet und beleuchtet danach alles, auch als Spiegelung. */
export function studioUmgebung(
  THREE: TH, renderer: THREE_NS.WebGLRenderer,
  farben: { key: number; fill: number; rim: number },
): THREE_NS.Texture {
  const raum = new THREE.Scene();
  const flaeche = (farbe: number, staerke: number, groesse: number, ort: [number, number, number]) => {
    const m = new THREE.MeshBasicMaterial({ color: farbe, side: THREE.DoubleSide });
    // Halb zu Weiß hin: Als Fläche färbt das Licht stärker als eine Lampe.
    m.color.lerp(new THREE.Color(0xffffff), 0.5).multiplyScalar(staerke);
    const mesh = new THREE.Mesh(new THREE.CircleGeometry(groesse, 40), m);
    mesh.position.set(...ort);
    mesh.lookAt(0, 0, 0);
    raum.add(mesh);
  };
  const himmel = new THREE.MeshBasicMaterial({ color: "#DCE6F0", side: THREE.BackSide });
  himmel.color.multiplyScalar(0.62);
  raum.add(new THREE.Mesh(new THREE.SphereGeometry(10, 32, 16), himmel));
  const boden = new THREE.MeshBasicMaterial({ color: "#E9F0F7", side: THREE.DoubleSide });
  boden.color.multiplyScalar(0.6);
  const unten = new THREE.Mesh(new THREE.CircleGeometry(9, 40), boden);
  unten.position.y = -3; unten.rotation.x = -Math.PI / 2;
  raum.add(unten);
  flaeche(farben.key, 11, 2.6, [-3.4, 5.2, 4.2]);
  flaeche(farben.fill, 2.2, 2.6, [5.2, 1.4, 4.4]);
  flaeche(farben.fill, 5, 1.3, [-3.6, 3.4, -5.0]);
  flaeche(farben.rim, 6, 1.3, [4.8, 3.0, -4.4]);

  const pmrem = new THREE.PMREMGenerator(renderer);
  const ziel = pmrem.fromScene(raum, 0.03);
  pmrem.dispose();
  raum.traverse((o) => {
    const mesh = o as THREE_NS.Mesh;
    if (!mesh.isMesh) return;
    mesh.geometry.dispose();
    (mesh.material as THREE_NS.Material).dispose();
  });
  return ziel.texture;
}

/** Weicher Schatten unter den Füßen, als Bild statt gerechnet: Ein echter
 *  Schatten aus der Lampe zöge lang und hart zur Seite. */
export function bodenSchatten(THREE: TH): THREE_NS.Mesh<THREE_NS.PlaneGeometry, THREE_NS.MeshBasicMaterial> {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d")!;
  const verlauf = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  for (let i = 0; i <= 12; i++) {
    const t = i / 12;
    verlauf.addColorStop(t, `rgba(13,32,52,${(0.62 * Math.pow(1 - t * t, 2.2)).toFixed(3)})`);
  }
  g.fillStyle = verlauf;
  g.fillRect(0, 0, 256, 256);
  const textur = new THREE.CanvasTexture(c);
  textur.colorSpace = THREE.SRGBColorSpace;
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(1, 1),
    new THREE.MeshBasicMaterial({ map: textur, transparent: true, depthWrite: false, toneMapped: false }),
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = 0.0004;
  mesh.renderOrder = -1;
  return mesh;
}
