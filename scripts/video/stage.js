/**
 * Draws the video at one moment: `draw(now)` puts a whole picture on the page. The page is the
 * landing page, for its fonts. The people are the ones of its story, drawn larger.
 */
(async () => {
  const { LETTERS, THREAD, EAR, EAR_COLOUR, EAR_GAP, EYE, HEAD, RECEIVER } = await import("/film/web/components/logo/shapes.ts");
  const { pose } = await import("/film/web/lib/logo-motion.ts");

  const [DARK, CREAM, AMBER, GREEN, RED] = ["#2b211b", "#fdf8f1", "#f2b134", "#1f6b4f", "#b8321f"];
  const [W, H, FLOOR] = [1920, 1080, 806]; // the words stand below the floor
  const { sin, cos, PI, min, max, abs, exp, floor } = Math;
  const clamp = (x, a = 0, b = 1) => min(b, max(a, x));
  const smooth = (x) => clamp(x) ** 2 * (3 - 2 * clamp(x));
  const out = (x) => 1 - (1 - clamp(x)) ** 3;
  const spring = (x) => (x <= 0 ? 0 : 1 - exp(-7 * x) * cos(11 * x));
  const n = (x) => Math.round(x * 100) / 100;
  /** A number from 0 to 1 that is always the same for the same place. */
  const chance = (i) => abs(sin(i * 127.1 + 311.7) * 43758.5453) % 1;

  document.head.insertAdjacentHTML(
    "beforeend",
    `<style>
      *, *::before, *::after { animation: none !important; transition: none !important; }
      html, body { margin: 0; width: ${W}px; height: ${H}px; overflow: hidden; }
      #stage, .layer { position: absolute; inset: 0; width: ${W}px; height: ${H}px; overflow: hidden; }
      .layer svg { position: absolute; inset: 0; overflow: visible; }
      .big { font-family: var(--font-baloo), var(--font-mukta); font-weight: 600; line-height: 1.06; }
      .words { position: absolute; left: 90px; right: 90px; color: ${DARK}; text-align: center; }
      .words span { display: inline-block; white-space: pre; }
      .phone { position: absolute; border: 11px solid ${DARK}; border-radius: 46px; overflow: hidden; background: ${CREAM};
        box-sizing: border-box; box-shadow: 0 22px 50px rgb(20 14 10 / .35); }
      .phone img { width: 100%; height: 100%; display: block; object-fit: cover; object-position: top; }
      .tap { position: absolute; width: 70px; height: 70px; margin: -35px; border-radius: 50%; background: ${AMBER}; border: 4px solid #fff; }
      .bubble { position: relative; background: #fff; color: ${DARK}; border-radius: 34px; padding: 16px 30px 14px; text-align: center;
        font-weight: 600; line-height: 1.25; text-wrap: balance; box-shadow: 0 8px 22px rgb(20 14 10 / .18); width: max-content; }
      .bubble::after { content: ""; position: absolute; left: var(--tail); bottom: -22px; border: 13px solid transparent; border-top-color: #fff; margin-left: -13px; }
      .card { position: absolute; background: ${CREAM}; color: ${DARK}; border-radius: 24px; box-shadow: 0 12px 30px rgb(20 14 10 / .25); text-align: center; }
    </style>`,
  );
  document.body.innerHTML = `<div id="stage"></div>`;

  // --- the string

  /** The red and yellow string along any line. On red and brown grounds it still shows. */
  const string = (d, width = 15, amber = false) => {
    const [core, twist] = amber ? [AMBER, RED] : [RED, AMBER];
    return `<path d="${d}" fill="none" stroke="${core}" stroke-width="${width}" stroke-linecap="round"/>
      <path d="${d}" fill="none" stroke="${twist}" stroke-width="${width}" stroke-dasharray="${width * 0.8} ${width * 2.1}"/>`;
  };
  const edge = (t) =>
    Array.from({ length: 13 }, (_, i) => [i * 160, FLOOR + 9 * sin(i * 0.9 + t * 0.7) + 4 * sin(i * 2.3 - t)]);
  const through = (points) =>
    points.slice(1).reduce((d, [x, y], i) => {
      const [a, b] = points[i];
      return `${d}C${n((a + x) / 2)} ${n(b)} ${n((a + x) / 2)} ${n(y)} ${n(x)} ${n(y)}`;
    }, `M${n(points[0][0])} ${n(points[0][1])}`);
  const band = (t) => `<path d="${through(edge(t))}V${H}H0Z" fill="${CREAM}"/>${string(through(edge(t)), 14)}`;

  // --- the people

  /** Their looks. They stand on 0, look to the right, and are about 300 high. */
  const LOOKS = {
    rohan: { skin: "#c07c4c", neck: "#a4683e", top: "#e0853c", fold: "#c96f28", hair: "short", colour: DARK },
    mammi: { skin: "#b3733f", neck: "#96592f", top: RED, fold: "#d9573f", hair: "bun", colour: "#5a5049", grey: true, glasses: true, bindi: true, sari: true },
    papa: { skin: "#a9693c", neck: "#8d542d", top: "#3f72a8", fold: "#315d8c", hair: "short", colour: "#7d746c", moustache: true },
    nani: { skin: "#b97a48", neck: "#99612f", top: "#83436f", fold: "#a35c8d", hair: "bun", colour: "#d8d2ca", glasses: true, bindi: true, sari: true },
    didi: { skin: "#c58455", neck: "#a86c40", top: "#2f8a63", fold: "#256f4f", hair: "long", colour: "#33241c", bindi: true },
    asha: { skin: "#a76a3e", neck: "#8b552e", top: "#e0a52c", fold: "#c98c17", hair: "bun", colour: "#3a2a20", bindi: true, sari: true },
  };
  const HAIR = {
    short: { front: "M-61 -38C-78 -128 34 -150 66 -84C42 -76 14 -88 -6 -104C-12 -80 -28 -70 -42 -68L-46 -36Z" },
    bun: { back: `<circle cx="-68" cy="-66" r="29"/>`, front: "M-62 -40C-76 -128 44 -142 63 -72C46 -74 22 -90 4 -106C-14 -86 -36 -70 -44 -34Z" },
    long: { back: `<path d="M-60 -60C-92 20 -84 66 -58 70L10 62L-10 -60Z"/>`, front: "M-61 -30C-78 -128 42 -146 64 -76C44 -78 20 -92 2 -108C-14 -86 -34 -70 -42 -26Z" },
  };
  const mouth = (open, smile) =>
    open > 0.12
      ? `<path d="M3 -31Q24 -25 45 -31C46 ${n(-20 + 26 * open)} 2 ${n(-20 + 26 * open)} 3 -31Z" fill="${DARK}"/>`
      : `<path d="M6 ${n(-27 - 3 * smile)}Q24 ${n(-27 + 13 * smile)} 42 ${n(-27 - 3 * smile)}" fill="none" stroke="${DARK}" stroke-width="7" stroke-linecap="round"/>`;

  /**
   * `faces` is 1 for right and -1 for left. `talk` opens the mouth, `arm` is what an arm does:
   * "phone" at the ear, "wave", or "up" with something in the hand.
   */
  const person = (who, x, y, size, { faces = 1, t = 0, talk = 0, smile = 1, tilt = 0, arm, look = 0, seed = 0 } = {}) => {
    const { skin, neck, top, fold, hair, colour, grey, glasses, bindi, sari, moustache } = LOOKS[who];
    const beat = (t + seed * 1.7) % 3.7;
    const blink = beat < 0.14 ? 0.12 : 1;
    const breath = 2.5 * sin(t * 2 + seed);
    const nod = tilt + 2.2 * sin(t * 1.7 + seed) - 5 * talk;
    const sway = arm === "wave" ? 16 * sin(t * 9 + seed) : 0;
    const eye = (cx) => `<ellipse cx="${cx + look}" cy="-58" rx="7.5" ry="${8 * blink}" fill="${DARK}"/>`;
    const arms = {
      phone: `<path d="M-96 -24C-160 -52 -140 -132 -84 -168" fill="none" stroke="${fold}" stroke-width="42" stroke-linecap="round"/>
        <circle cx="-76" cy="-176" r="21" fill="${skin}"/>
        <rect x="-92" y="-262" width="38" height="86" rx="9" fill="${DARK}" transform="rotate(8 -73 -210)"/>`,
      wave: `<g transform="rotate(${n(sway)} 100 -60)"><path d="M96 -30Q150 -70 142 -150" fill="none" stroke="${fold}" stroke-width="38" stroke-linecap="round"/><circle cx="142" cy="-176" r="22" fill="${skin}"/></g>`,
      up: `<path d="M92 -26Q150 -40 158 -108" fill="none" stroke="${fold}" stroke-width="40" stroke-linecap="round"/><circle cx="160" cy="-126" r="22" fill="${skin}"/>`,
    };
    return `<g transform="translate(${n(x)} ${n(y)}) scale(${n(size * faces)} ${n(size)})">
      <g transform="translate(0 ${n(breath)})">
        ${HAIR[hair].back ? `<g transform="translate(0 -152) rotate(${n(nod)})" fill="${colour}">${HAIR[hair].back}</g>` : ""}
        <path d="M-122 30C-126 -78 -84 -128 0 -128C84 -128 126 -78 122 30Z" fill="${top}"/>
        ${sari ? `<path d="M-46 -122C-30 -50 40 0 118 22L122 30C126 -78 84 -128 0 -128Z" fill="${fold}"/><path d="M-46 -122C-30 -50 40 0 118 22" fill="none" stroke="${AMBER}" stroke-width="13"/>` : `<path d="M-30 -126Q0 -92 30 -126" fill="none" stroke="${fold}" stroke-width="10"/>`}
        <path d="M-28 -170H28V-126Q0 -98 -28 -126Z" fill="${neck}"/>
        <g transform="translate(0 -152) rotate(${n(nod)})">
          <circle cx="0" cy="-58" r="62" fill="${skin}"/>
          <path d="${HAIR[hair].front}" fill="${colour}"/>
          ${grey ? `<path d="M-30 -116Q6 -134 40 -108" stroke="#cfc4b8" stroke-width="8" fill="none" stroke-linecap="round"/>` : ""}
          ${bindi ? `<circle cx="27" cy="-83" r="6.5" fill="${RED}"/>` : ""}
          ${glasses ? `<g fill="#fff" fill-opacity=".5" stroke="${DARK}" stroke-width="6"><circle cx="4" cy="-58" r="19"/><circle cx="46" cy="-58" r="17"/><path d="M-15 -60L-46 -68M23 -58H29" fill="none"/></g>` : ""}
          ${eye(6)}${eye(44)}
          ${moustache ? `<path d="M2 -34Q24 -50 46 -34Q24 -38 2 -34Z" fill="${colour}" stroke="${colour}" stroke-width="7" stroke-linejoin="round"/><g transform="translate(0 7)">${mouth(talk, smile)}</g>` : mouth(talk, smile)}
        </g>
        ${arm ? arms[arm] : ""}
      </g></g>`;
  };

  // --- the elephant

  const set = (attributes) => Object.entries(attributes).map(([name, value]) => `${name}="${value}"`).join(" ");
  /** He is 100 wide and stands with his chin on `y`. `state` is one of the logo's. */
  const elephant = (x, y, size, { t = 0, state = "company", ground = GREEN, receiver = CREAM } = {}) => {
    const at = pose(state, state, t);
    return `<g transform="translate(${n(x)} ${n(y - 95 * size)}) scale(${n(size)})"><g ${set(at.all)}>
      <circle fill="none" stroke="${AMBER}" stroke-width="2" ${set(at.ring1)}/><circle fill="none" stroke="${AMBER}" stroke-width="2" ${set(at.ring2)}/>
      <g ${set(at.elephant)}><circle ${set(HEAD)} fill="${AMBER}"/></g>
      <path ${set(at.trunk)}/>
      <g ${set(at.elephant)}><g ${set(at.ear)}><path d="${EAR}" stroke="${ground}" stroke-width="${EAR_GAP}" fill="${EAR_COLOUR}"/></g>
        <ellipse cx="${EYE.cx}" cy="${EYE.cy}" rx="${EYE.r}" fill="${DARK}" ${set(at.eye)}/></g>
      ${at.phone ? `<g ${set(at.phone)}><path d="${RECEIVER.handle}" fill="none" stroke="${receiver}" stroke-width="${RECEIVER.width}" stroke-linecap="round"/>
        ${RECEIVER.ends.map((end) => `<rect ${set(end)} fill="${receiver}"/>`).join("")}</g>` : ""}
    </g></g>`;
  };

  // --- things around them

  const ground = (colour) => `<rect width="${W}" height="${H}" fill="${colour}"/>`;
  const halo = (x, y, r, colour, t = 0) => `<circle cx="${x}" cy="${y}" r="${n(r * (0.6 + 0.4 * spring(t * 1.6)))}" fill="${colour}"/>`;
  const rays = (x, y, colour, t) =>
    `<g fill="${colour}" transform="rotate(${n(t * 3)} ${x} ${y})">${Array.from({ length: 12 }, (_, i) => `<path d="M${x} ${y}L${x + 2200} ${y - 290}V${y + 290}Z" transform="rotate(${i * 30} ${x} ${y})"/>`).join("")}</g>`;
  const stars = (t, colour = CREAM) =>
    Array.from({ length: 46 }, (_, i) => `<circle cx="${n(chance(i) * W)}" cy="${n(chance(i + 90) * 620)}" r="${n(2 + 3 * chance(i + 7))}" fill="${colour}" opacity="${n(0.35 + 0.45 * abs(sin(t * 1.3 + i)))}"/>`).join("");
  const moon = (x, y, r) => `<path d="M${x} ${y - r}A${r} ${r} 0 1 1 ${x - r} ${y + r * 0.35}A${r * 0.86} ${r * 0.86} 0 0 0 ${x} ${y - r}Z" fill="#f6e3a6"/>`;
  const lights = (from, to, t) => {
    const at = (k) => [from + (to - from) * k, -6 + 190 * k * (1 - k)];
    const count = floor((to - from) / 92);
    return `<path d="M${from} -6Q${(from + to) / 2} 89 ${to} -6" fill="none" stroke="#2f8a63" stroke-width="5"/>${Array.from({ length: count }, (_, i) => {
      const [x, y] = at((i + 1) / (count + 1));
      return `<circle cx="${n(x)}" cy="${n(y / 1 + 8)}" r="${i % 2 ? 13 : 17}" fill="${(i + floor(t * 2)) % 3 ? "#f08a24" : AMBER}"/>`;
    }).join("")}`;
  };
  const city = (t, dark = "#174b3a", lit = "#d9a52f") =>
    [[-20, 330, 130], [118, 200, 150], [276, 390, 140], [424, 270, 118]]
      .map(([x, y, w], b) => `<rect x="${x}" y="${y}" width="${w}" height="${FLOOR - y + 30}" fill="${dark}"/>${Array.from({ length: 12 }, (_, i) => {
        const [wx, wy] = [x + 24 + (i % 2) * (w / 2 - 6), y + 34 + floor(i / 2) * 76];
        return wy < FLOOR - 40 ? `<rect x="${n(wx)}" y="${wy}" width="28" height="38" rx="4" fill="${lit}" opacity="${chance(b * 20 + i + floor(t / 2.5)) > 0.35 ? 1 : 0.25}"/>` : "";
      }).join("")}`)
      .join("");
  const hills = (colour) => `<path d="M0 ${FLOOR - 40}Q420 ${FLOOR - 150} 900 ${FLOOR - 50}T1920 ${FLOOR - 90}V${H}H0Z" fill="${colour}"/>`;
  const petals = (t, many = 26) =>
    Array.from({ length: many }, (_, i) => {
      const y = ((chance(i) * 1000 + t * (70 + 90 * chance(i + 3))) % 1000) - 60;
      const x = chance(i + 50) * W + 40 * sin(t * 1.5 + i);
      return `<ellipse cx="${n(x)}" cy="${n(y)}" rx="15" ry="7" fill="${[AMBER, "#f08a24", RED][i % 3]}" transform="rotate(${n(t * 90 + i * 40)} ${n(x)} ${n(y)})"/>`;
    }).join("");
  const hearts = (x, y, t) =>
    [0, 0.8, 1.6, 2.4].map((from, i) => {
      const age = ((t + from) % 3.2) / 3.2;
      const size = 1.5 * smooth(age * 4) * (0.8 + 0.3 * chance(i));
      return `<path d="M0 8C-22 -10 -10 -26 0 -13C10 -26 22 -10 0 8Z" fill="${i % 2 ? AMBER : "#e4573d"}" opacity="${n(1 - smooth((age - 0.6) / 0.4))}" transform="translate(${n(x + 46 * sin(i * 2.4 + t))} ${n(y - 210 * age)}) scale(${n(size)})"/>`;
    }).join("");
  const waves = (x, y, t, colour = AMBER) =>
    [0, 1, 2].map((i) => {
      const on = (floor(t * 6) % 3) >= i ? 1 : 0.2;
      return [-1, 1].map((side) => `<path d="M${x + side * (196 + i * 34)} ${y - 90 - i * 22}Q${x + side * (232 + i * 40)} ${y} ${x + side * (196 + i * 34)} ${y + 90 + i * 22}" fill="none" stroke="${colour}" stroke-width="12" stroke-linecap="round" opacity="${on}"/>`).join("");
    }).join("");
  const svg = (inside) => `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${inside}</svg>`;

  const phone = (shot, x, y, width, { turn = 0, scale = 1 } = {}) => {
    const k = (width - 22) / 390;
    const tap = shot.tap
      ? `<span class="tap" style="left:${n(shot.tap[0] * k)}px;top:${n(shot.tap[1] * k)}px;opacity:${n(0.75 * (1 - shot.tap[2]))};transform:scale(${n(0.5 + shot.tap[2])})"></span>`
      : "";
    return `<div class="phone" style="left:${n(x)}px;top:${n(y)}px;width:${width}px;height:${n(760 * k + 22)}px;transform:rotate(${n(turn)}deg) scale(${n(scale)})"><img src="/film/${shot.src}">${tap}</div>`;
  };
  /** A bubble whose tail points at `x`, and whose foot is on `y`. It never leaves the picture. */
  const bubble = (text, x, y, t, { size = 40, width = 470 } = {}) => {
    const left = clamp(x, width / 2 + 24, W - width / 2 - 24);
    const k = spring(t * 2.4);
    return `<div style="position:absolute;left:${n(left - width / 2)}px;width:${width}px;bottom:${n(H - y)}px;display:flex;justify-content:center;transform-origin:${n(x - left + width / 2)}px 100%;transform:scale(${n(max(0, k))})">
      <div class="bubble" style="max-width:${width}px;font-size:${size}px;--tail:${n(50 + ((x - left) / width) * 60)}%">${text}</div></div>`;
  };
  const card = (html, x, y, width, t, turn, style = "") =>
    `<div class="card" style="left:${n(x - width / 2)}px;top:${n(y)}px;width:${width}px;transform-origin:50% -30px;transform:rotate(${n(turn + 3 * exp(-1.5 * max(0, t)) * sin(t * 6))}deg) scale(${n(max(0, spring(t * 2)))});${style}">${html}</div>`;
  const peg = (x, y) => `<rect x="${n(x - 8)}" y="${n(y - 14)}" width="16" height="42" rx="5" fill="${AMBER}" stroke="#c98c17" stroke-width="3"/>`;

  /** The sentence below the picture. Its words come one after the other. */
  const words = (now) => {
    const line = (now.band ?? []).findLast(([from]) => now.t >= from);
    if (!line) return "";
    const [from, text, who, over = 0.09] = line;
    const size = who ? 74 : text.length > 34 ? 88 : 104;
    const top = who ? 846 : 876;
    const spans = text.split(" ").map((word, i) => {
      const k = out((now.t - from - i * over) / 0.3);
      return `<span style="opacity:${n(k)};transform:translateY(${n((1 - k) * 34)}px)">${word}</span>`;
    });
    const name = who ? `<p class="big" style="font-size:44px;color:${GREEN};margin:0">${who}</p>` : "";
    return `<div class="words" style="top:${top}px">${name}<p class="big" style="font-size:${size}px;margin:0;text-wrap:balance">${spans.join(" ")}</p></div>`;
  };

  // --- the scenes. Each returns what stands above the words.

  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const EVENINGS = { 0: ["#d9782f", "#e8934c"], 1: ["#174b3a", "#1f6b4f"], 3: ["#4c625c", "#5f7771"], 5: ["#83436f", "#9a5a86"] };
  /** Where the two stand when there are phones between them. */
  const [YOU, HER] = [212, 1708];

  const call = (now, { sky, glow, evening, title }) => {
    const { t, talk, said } = now;
    const alone = now.alone ?? -1;
    const drop = now.ai ? 1 - smooth(alone / 0.7) : 0;
    const tight = now.ai ? spring(max(0, alone - 0.25)) : now.linked >= 0 ? spring(now.linked) : 0;
    const rise = now.ai ? smooth(now.rise / 0.6) * drop : 0;
    const top = FLOOR + 8 - 300 * rise;
    const grip = [902, top + 112 - (rise ? 6 * talk.ai : 0)];
    const hum = tight > 0.5 ? 12 * max(talk.you, talk.her) * sin(t * 40) : 0;
    const sag = 470 - 400 * clamp(tight, 0, 1.2) + hum;
    const line = rise > 0.05 && tight < 0.05
      ? `M770 330C790 ${n(grip[1] + 120)} 850 ${n(grip[1] + 90)} ${grip[0]} ${n(grip[1])}C960 ${n(grip[1] + 90)} 1120 ${n(grip[1] + 120)} 1150 330`
      : `M770 330Q960 ${n(330 + sag)} 1150 330`;
    const chip = now.sent ? smooth(now.sent) : 0;
    const link = chip > 0 && chip < 1 ? `<g transform="translate(${n(770 + 380 * chip)} ${n(330 - 190 * sin(PI * chip))}) rotate(${n(-14 + 28 * chip)})"><rect x="-74" y="-38" width="148" height="76" rx="38" fill="#fff"/><path d="M-10 10L10 -10M-14 -6l-9 9a15 15 0 0 0 21 21l9 -9M14 6l9 -9a15 15 0 0 0 -21 -21l-9 9" fill="none" stroke="#3f72a8" stroke-width="8" stroke-linecap="round" transform="translate(0 0) scale(1.05)"/></g>` : "";
    const ringing = now.ringing ? waves(1300, 410, t) : "";
    const shake = now.ringing ? 2.4 * sin(t * 45) : 0;
    const busy = now.busy;
    const holds = now.atEar;
    return `${svg(`${ground(sky)}${evening ? stars(t) + moon(960, 118, 52) : `<circle cx="960" cy="112" r="62" fill="#fdf3d3"/>`}${city(t, evening ? "#0f3a2c" : "#a9571c", evening ? "#d9a52f" : "#fbe3a4")}
        ${halo(HER, 560, 330, glow, t + 1)}${lights(1130, 1930, t)}${hills(evening ? "#134534" : "#c4682a")}`)}
      ${svg(`${string(line, 16, true)}${ringing}${link}
        ${person("rohan", YOU, FLOOR + 6, 1.16, { t, talk: talk.you, smile: busy ? 0.1 : 1, tilt: busy ? 13 : 0, look: busy ? 4 : 0, arm: holds ? "phone" : undefined })}
        ${busy ? `<path d="M196 ${FLOOR + 6}L226 ${FLOOR - 128}H412L392 ${FLOOR + 6}Z" fill="#fff" stroke="${DARK}" stroke-width="7" stroke-linejoin="round"/><circle cx="312" cy="${FLOOR - 62}" r="12" fill="${AMBER}"/>` : ""}
        ${person("mammi", HER, FLOOR + 6, 1.16, { faces: -1, t, seed: 2, talk: talk.her, smile: now.waiting ? 0.2 : 1, arm: holds || now.herEar ? "phone" : undefined })}
        ${rise > 0.01 ? elephant(850, top + 95 * 2.75 + 14, 2.75, { t, state: talk.ai > 0.1 ? "hello" : "company", ground: sky }) : ""}
        ${tight > 0.6 && now.love ? hearts(960, 330, t) : ""}`)}
      ${phone(now.me, 440, 96, 330)}${phone(now.them, 1150, 96, 330, { turn: shake })}
      ${said ? bubble(said[1], { you: 236, her: 1684, ai: 948 }[said[0]], said[0] === "ai" ? 468 : 398, now.t - said[2], { width: said[0] === "ai" ? 350 : 408, size: said[0] === "ai" ? 38 : 40 }) : ""}
      ${title ?? ""}`;
  };

  const SCENES = {
    week: (now) => {
      const { t } = now;
      const [today, since] = now.days.findLast(([, at]) => t >= at);
      const [sky, glow] = EVENINGS[today];
      const string7 = (at) => 330 + at * 210;
      const y7 = (at) => 74 + 46 * (1 - ((at - 3) / 3) ** 2);
      return `${svg(`${ground(sky)}${today === 0 ? `<circle cx="1000" cy="560" r="130" fill="#f7cf86"/>` : today === 3 ? "" : stars(t) + moon(1010, 330, 62)}${hills("rgb(0 0 0 / .14)")}
        <g transform="translate(0 0)">${city(t, "rgb(0 0 0 / .28)", "#f0c04a")}</g>${halo(1470, 560, 300, glow, t + 1)}
        ${today === 3 ? Array.from({ length: 60 }, (_, i) => { const y = (chance(i) * 900 + t * 1100) % 900; return `<path d="M${n(chance(i + 40) * W)} ${n(y - 60)}l-12 46" stroke="#cfe0db" stroke-width="5" stroke-linecap="round" opacity=".5"/>`; }).join("") : ""}
        ${string(`M-20 ${y7(-1.4)}Q960 176 1940 ${y7(-1.4)}`, 13, today !== 0)}
        ${DAYS.map((day, at) => {
          const on = at === today;
          const k = on ? 1 + 0.5 * spring((t - since) * 2) : 1;
          return `<g transform="translate(${string7(at)} ${n(y7(at) + 8)}) scale(${n(k)})"><circle r="33" fill="${on ? AMBER : at < today ? DARK : CREAM}" stroke="${DARK}" stroke-width="5"/><text y="10" text-anchor="middle" font-size="27" font-weight="700" font-family="var(--font-baloo)" fill="${at < today ? CREAM : DARK}">${day}</text></g>`;
        }).join("")}
        ${person("rohan", 620, FLOOR + 6, 1.55, { t, smile: [0.6, -0.5, 0, -0.4, 0, -0.9][today], tilt: [0, 10, 0, 12, 0, 18][today], })}
        ${today === 0 ? "" : `<path d="M610 ${FLOOR + 6}L650 ${FLOOR - 190}H916L886 ${FLOOR + 6}Z" fill="#fff" stroke="${DARK}" stroke-width="9" stroke-linejoin="round"/><circle cx="764" cy="${FLOOR - 92}" r="17" fill="${AMBER}"/>`}
        ${person("mammi", 1470, FLOOR + 6, 1.3, { faces: -1, t, seed: 3, smile: [0.6, 0.2, 0, -0.1, 0, -0.5][today], tilt: today > 1 ? 12 : 0 })}
        <rect x="1216" y="${FLOOR - 128}" width="66" height="118" rx="13" fill="${DARK}"/><rect x="1225" y="${FLOOR - 116}" width="48" height="88" rx="6" fill="#5f6b60"/>`)}
        ${bubble(now.thoughts[today], 640, 330, t - since, { size: 50, width: 720 })}`;
    },
    hello: (now) => {
      const { t } = now;
      const k = 3.05;
      const long = 176.1;
      const thread = `M${THREAD.from} ${THREAD.y}C${THREAD.from + THREAD.lean} ${THREAD.y + THREAD.sag} ${THREAD.to - THREAD.lean} ${THREAD.y + THREAD.sag} ${THREAD.to} ${THREAD.y}`;
      const hangs = out((t - 0.75) / 0.5);
      return svg(`${ground(GREEN)}${halo(960, 400, 440, "#2a7d5d", t)}${petals(t)}
        <g transform="translate(${960 - 197 * k} 420) scale(${k})">
          ${LETTERS.map(({ d, mid }, i) => { const s = spring((t - 0.12 - i * 0.07) * 2); return `<path d="${d}" fill="${CREAM}" transform="translate(${mid} 0) scale(${n(max(0, s))}) translate(${-mid} ${n((1 - s) * -30)})"/>`; }).join("")}
          <g stroke-linecap="round" fill="none" stroke-width="${THREAD.width}"><path d="${thread}" stroke="${AMBER}" stroke-dasharray="${n(long * hangs)} 400"/>${hangs === 1 ? `<path d="${thread}" stroke="${RED}" stroke-linecap="butt" stroke-dasharray="6 23" stroke-dashoffset="-14"/>` : ""}</g>
        </g>
        ${elephant(1500, FLOOR + 330 - 340 * spring(t * 1.4 - 0.6), 3.3, { t, state: "welcome", ground: GREEN })}`);
    },
    direct: (now) => call(now, { sky: "#1f6b4f", glow: "#2f8a63", evening: true }),
    join: (now) => call(now, { sky: "#e08a3e", glow: "#efaa5c", evening: false }),
    busy: (now) => call(now, { sky: "#5b3560", glow: "#7c4d80", evening: true }),
    recap: (now) => {
      const { t } = now;
      return `${svg(`${ground("#f2b134")}${rays(960, 620, "#f6c765", t)}${halo(330, 560, 330, "#fbe3a4", t + 0.4)}
        ${string("M-20 20Q900 190 1940 -10", 14)}
        ${person("rohan", 320, FLOOR + 6, 1.5, { t, smile: 1, arm: "up" })}
        <rect x="528" y="${FLOOR - 270}" width="64" height="112" rx="13" fill="${DARK}" transform="rotate(12 560 ${FLOOR - 215})"/>`)}
        ${phone(now.shot, 1320, 34, 382, { turn: 2 * sin(t) })}
        ${now.cards.map(([at, small, text], i) => t < at ? "" : card(`<p style="margin:0;font-size:32px;color:#6b5c51;font-weight:600">${small}</p><p class="big" style="margin:0;font-size:54px">${text}</p>`, 930 + (i % 2 ? 50 : -30), 150 + i * 205, 610, t - at, [-3, 2, -2][i], "padding:22px 20px 18px")).join("")}`;
    },
    secret: (now) => {
      const { t } = now;
      const hide = spring((t - now.hideAt) * 1.5);
      const sweater = `<g transform="translate(960 ${n(410 + 720 * smooth((t - now.hideAt) / 0.5))}) scale(1.5) rotate(${n(4 * sin(t * 2))})">
        <path d="M-60 -110Q0 -78 60 -110L150 -70L190 90L128 106L104 10V150H-104V10L-128 106L-190 90L-150 -70Z" fill="${RED}" stroke="#8f2616" stroke-width="8" stroke-linejoin="round"/>
        <path d="M-104 30L-78 4L-52 30L-26 4L0 30L26 4L52 30L78 4L104 30" fill="none" stroke="${AMBER}" stroke-width="13"/><path d="M-100 84H100M-104 128H104" stroke="${CREAM}" stroke-width="8" stroke-dasharray="10 12"/></g>`;
      return svg(`${ground("#83436f")}${rays(960, 480, "#8f4f7b", t)}${petals(t, 14)}${sweater}
        ${person("rohan", 330, FLOOR + 6, 1.4, { t, smile: 0.1, tilt: -6, look: 5 })}
        ${person("mammi", 1590, FLOOR + 6, 1.4, { faces: -1, t, seed: 2, smile: 1 })}
        <text x="470" y="250" font-size="190" font-weight="700" font-family="var(--font-baloo)" fill="${AMBER}" opacity="${n(smooth(t * 3))}" transform="rotate(${n(6 * sin(t * 3))} 500 200)">?</text>
        ${elephant(685, FLOOR + 640 - 640 * hide, 5.6, { t, state: "calm", ground: "#83436f" })}`);
    },
    tell: (now) => {
      const { t } = now;
      const done = t - now.doneAt;
      return `${svg(`${ground("#24705f")}${halo(1560, 520, 330, "#2f8674", t + 0.4)}${lights(0, 1000, t)}${hills("#1c5a4c")}
        ${person("rohan", 330, FLOOR + 6, 1.45, { t, talk: now.talk.you, smile: 1, arm: done > 0 ? "up" : undefined })}
        ${elephant(1370, FLOOR + 12, 4.1, { t, state: done > 0 ? "goodbye" : "company", ground: "#2f8674" })}`)}
        ${phone(now.shot, 800, 48, 372, { turn: 1.5 * sin(t) })}
        ${now.said ? bubble(now.said[1], 330, 325, t - now.said[2], { width: 640, size: 44 }) : ""}
        ${done > 0 ? card(`<p class="big" style="margin:0;font-size:66px;line-height:1;color:${CREAM};background:${RED};border-radius:24px 24px 0 0;padding:16px 0 8px">Sunday</p><p class="big" style="margin:0;font-size:92px;line-height:1.1;padding-top:12px">6 PM</p><p style="margin:0;font-size:44px;font-weight:600;padding-bottom:16px">Call Mammi</p>`, 1560, 70, 370, done, 4) : ""}`;
    },
    family: (now) => {
      const { t } = now;
      const seats = [["rohan", 190, 740, 1], ["didi", 445, 500, 1], ["nani", 735, 420, 1], ["papa", 1010, 505, -1], ["mammi", 1240, 740, -1]];
      return `${svg(`${ground(AMBER)}${rays(720, 520, "#f6c765", t)}${halo(720, 520, 400, "#fbe3a4", t + 0.3)}
        ${seats.map(([who, x, y, faces], i) => { const k = spring((t - 0.15 - i * 0.16) * 2); return k > 0 ? person(who, x, y + 40, 0.86 * k, { faces, t, seed: i * 1.3, arm: "wave" }) : ""; }).join("")}
        <ellipse cx="720" cy="640" rx="330" ry="120" fill="#174b3a"/><ellipse cx="720" cy="618" rx="330" ry="120" fill="#2f8a63"/>
        ${elephant(610, 670, 2.2, { t, state: "company", ground: "#2f8a63" })}`)}
        ${phone(now.shot, 1430, 34, 382, { turn: 1.5 * sin(t + 1) })}`;
    },
    languages: (now) => {
      const { t } = now;
      const people = [["rohan", 200, 1], ["nani", 580, 1], ["didi", 960, 1], ["papa", 1340, -1], ["mammi", 1720, -1]];
      const spots = [[250, 200], [610, 130], [960, 210], [1310, 130], [1660, 205], [170, 350], [500, 320], [800, 375], [1130, 345], [1450, 330], [1760, 360]];
      return `${svg(`${ground("#5aa7c4")}${rays(960, 700, "#6bb4cf", t)}
        <g fill="#fff" opacity=".75">${[[120, 90], [900, 60], [1700, 70]].map(([x, y], i) => `<path d="M${x + 20 * sin(t + i)} ${y}h170a34 34 0 0 0 -12 -66a52 52 0 0 0 -98 -12a40 40 0 0 0 -60 78z"/>`).join("")}</g>${hills("#2f8a63")}
        ${people.map(([who, x, faces], i) => person(who, x, FLOOR + 6, 1.02, { faces, t, seed: i, talk: max(0, sin(t * 9 + i * 2)) * 0.8 })).join("")}`)}
        ${spots.map(([x, y], i) => t < 0.15 + i * 0.13 ? "" : bubble(now.greetings[i], x, y + 60, t - 0.15 - i * 0.13, { size: 44, width: 330 })).join("")}`;
    },
    translate: (now) => {
      const { t } = now;
      const over = smooth((t - 0.9) / 0.9);
      return `${svg(`${ground("#5aa7c4")}${halo(960, 560, 300, "#83c3da", t + 0.5)}${hills("#2f8a63")}
        ${string(`M470 520C520 720 700 690 893 ${FLOOR - 182}C1060 690 1380 740 1450 520`, 16)}
        ${person("didi", 330, FLOOR + 6, 1.45, { t, talk: t < 1 ? max(0, sin(t * 14)) : 0, arm: "phone" })}
        ${person("nani", 1590, FLOOR + 6, 1.45, { faces: -1, t, seed: 1, talk: 0, smile: t > 1.8 ? 1 : 0.2, arm: "phone" })}
        ${elephant(830, FLOOR + 12, 3.4, { t, state: "hello", ground: "#83c3da" })}`)}
        ${bubble("কেমন আছো?", 420, 330, t - 0.1, { size: 62, width: 520 })}
        ${over > 0 ? bubble("எப்படி இருக்கீங்க?", 1500, 330, t - 1.5, { size: 58, width: 620 }) : ""}`;
    },
    trust: (now) => {
      const { t } = now;
      const art = [
        `<svg viewBox="0 0 220 200" style="position:static;display:block;margin:0 auto;width:280px;height:254px">${elephant(10, 196, 2, { t, state: "hello", ground: CREAM, receiver: DARK })}</svg>`,
        `<svg viewBox="0 0 220 200" style="position:static;display:block;margin:0 auto;width:280px;height:254px"><path d="M76 20H144L190 66V134L144 180H76L30 134V66Z" fill="${RED}"/><path d="M74 100V74a10 10 0 0 1 20 0v-16a10 10 0 0 1 20 0v14a10 10 0 0 1 20 0v14a9 9 0 0 1 18 0v30c0 26 -16 42 -40 42c-24 0 -32 -12 -48 -40a10 10 0 0 1 10 -18z" fill="${CREAM}"/></svg>`,
        `<svg viewBox="0 0 220 200" style="position:static;display:block;margin:0 auto;width:280px;height:254px"><path d="M58 66H162L152 184H68Z" fill="${GREEN}"/><path d="M88 88L92 162M110 88V162M132 88L128 162" stroke="${CREAM}" stroke-width="9" stroke-linecap="round"/><g transform="rotate(${n(-14 * spring((t - (now.at[2] ?? 0) - 0.4) * 2))} 60 54)"><rect x="46" y="38" width="128" height="20" rx="9" fill="${DARK}"/><path d="M90 38V24H130V38" fill="none" stroke="${DARK}" stroke-width="10"/></g></svg>`,
      ];
      const spots = [[370, 176], [960, 216], [1550, 176]];
      return `${svg(`${ground("#123c2e")}${stars(t)}${string("M-20 70Q960 330 1940 70", 15, true)}`)}
        ${spots.map(([x, y], i) => t < now.at[i] ? "" : card(`${art[i]}<p class="big" style="margin:12px 0 0;font-size:58px">${now.cards[i]}</p>`, x, y, 520, t - now.at[i], [-3, 1, 3][i], "padding:26px 14px 22px")).join("")}
        ${svg(spots.map(([x, y], i) => t < now.at[i] ? "" : peg(x, y - 4)).join(""))}`;
    },
    setup: (now) => {
      const { t } = now;
      return `${svg(`${ground("#efaa5c")}${rays(1500, 560, "#f3b973", t)}
        ${string("M640 -20V820", 15)}
        ${now.steps.map(([at], i) => { const k = t >= at ? spring((t - at) * 2) : 0; return `<circle cx="640" cy="${190 + i * 215}" r="${n(40 + 14 * min(1, k))}" fill="${k ? GREEN : CREAM}" stroke="${DARK}" stroke-width="7"/>${k ? `<path d="M616 ${190 + i * 215}l17 18l32 -36" fill="none" stroke="${CREAM}" stroke-width="12" stroke-linecap="round" stroke-linejoin="round" transform-origin="640 ${190 + i * 215}" transform="scale(1)"/>` : ""}`; }).join("")}
        ${person("rohan", 1660, FLOOR + 6, 1.35, { faces: -1, t, smile: 1, arm: t > now.steps[2][0] ? "wave" : undefined })}`)}
        ${phone(now.shot, 130, 34, 382, { turn: 1.5 * sin(t) })}
        ${now.steps.map(([at, text], i) => `<p class="big" style="position:absolute;left:730px;top:${150 + i * 215}px;margin:0;font-size:78px;color:${DARK};opacity:${n(0.25 + 0.75 * out((t - at) / 0.3))};transform:translateX(${n((1 - out((t - at) / 0.3)) * -26)}px)">${text}</p>`).join("")}`;
    },
    end: (now, small) => {
      const { t } = now;
      const y = (x) => 40 + 90 * (1 - ((x - 960) / 1100) ** 2);
      return `${svg(`${ground("#123c2e")}${stars(t)}${string("M-40 40Q960 220 1960 40", 14, true)}`)}
        ${small ? "" : now.pictures.map((one, i) => {
          const x = 200 + i * 380;
          const k = spring((t - i * 0.1) * 2);
          return `<div class="card" style="left:${x - 172}px;top:${n(y(x) + 12)}px;width:344px;height:194px;overflow:hidden;border:9px solid ${CREAM};border-radius:16px;box-sizing:border-box;transform-origin:50% 0;transform:rotate(${n([-3, 2, -1.5, 3, -2][i] + 1.5 * sin(t * 1.6 + i))}deg) scale(${n(max(0, k))})"><div style="position:absolute;left:0;top:0;width:${W}px;height:${H}px;transform-origin:0 0;transform:scale(${326 / W})">${whole(one)}</div></div>`;
        }).join("")}
        ${svg(`${now.pictures.map((_, i) => peg(200 + i * 380, y(200 + i * 380) + 16)).join("")}
          ${[["nani", 180, 1], ["rohan", 440, 1], ["mammi", 1480, -1], ["papa", 1740, -1]].map(([who, x, faces], i) => { const k = spring((t - 0.4 - i * 0.12) * 1.8); return person(who, x, FLOOR + 6 + 330 * (1 - k), 1.05, { faces, t, seed: i, arm: "wave" }); }).join("")}
          <g transform="translate(${960 - 197 * 1.95} 560) scale(1.95)">${LETTERS.map(({ d, mid }, i) => { const s = spring((t - 0.3 - i * 0.05) * 2); return `<path d="${d}" fill="${CREAM}" transform="translate(${mid} 0) scale(${n(max(0, s))}) translate(${-mid} 0)"/>`; }).join("")}
          <path d="M${THREAD.from} ${THREAD.y}C${THREAD.from + THREAD.lean} ${THREAD.y + THREAD.sag} ${THREAD.to - THREAD.lean} ${THREAD.y + THREAD.sag} ${THREAD.to} ${THREAD.y}" fill="none" stroke="${AMBER}" stroke-width="${THREAD.width}" stroke-linecap="round" opacity="${n(out((t - 0.8) / 0.4))}"/></g>`)}
        <p style="position:absolute;inset:1010px 0 auto;margin:0;text-align:center;font-size:31px;color:#6b5c51;z-index:3">${now.small}</p>`;
    },
  };

  /** A whole picture: the scene, and the words on their paper below it. */
  function whole(now) {
    const note = now.scene === "end";
    const over = SCENES[now.scene](now);
    // The camera leans towards whoever speaks. It stays on the ground, so the paper doesn't move.
    const [at, near] = now.camera ?? [0.5, 1];
    return `<div style="position:absolute;inset:0;transform-origin:${n(at * 100)}% ${FLOOR}px;transform:scale(${near.toFixed(4)})">${over.replace(/<p style="position:absolute;inset:1010px[^]*$/, "")}</div>${svg(band(now.t + now.scene.length))}
      ${note ? `<p style="position:absolute;inset:1012px 0 auto;margin:0;text-align:center;font-size:31px;color:#6b5c51">${now.small}</p>` : ""}${words(now)}`;
  }

  /** The string sweeps from right to left, and the next scene follows behind it. */
  const sweep = (k) => {
    const points = Array.from({ length: 7 }, (_, i) => [
      W + 170 - (W + 340) * smooth(k) + 90 * sin(i * 1.1 + k * 5),
      -60 + i * 200,
    ]);
    const d = points.slice(1).reduce((all, [x, y], i) => {
      const [a, b] = points[i];
      return `${all}C${n(a)} ${n((b + y) / 2)} ${n(x)} ${n((b + y) / 2)} ${n(x)} ${n(y)}`;
    }, `M${n(points[0][0])} ${n(points[0][1])}`);
    return d;
  };

  window.draw = async (now) => {
    const stage = document.querySelector("#stage");
    if (now.before) {
      const d = sweep(now.sweep);
      stage.innerHTML = `<div class="layer">${whole(now.before)}</div>
        <div class="layer" style="clip-path:path('${d}H${W + 400}V-60Z')">${whole(now)}</div>
        <div class="layer">${svg(string(d, 30))}</div>`;
    } else stage.innerHTML = `<div class="layer">${whole(now)}</div>`;
    await Promise.all([...stage.querySelectorAll("img")].map((image) => image.decode()));
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  };
  window.ready = true;
})();
