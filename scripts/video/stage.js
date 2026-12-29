/**
 * Draws the film at one moment: `draw(now)` puts a whole picture on the page. The page is the
 * landing page, for its fonts. The people are the ones of its story, drawn larger. `now.c` says
 * when things happen in a scene, in seconds from its beginning.
 */
(async () => {
  const { LETTERS, THREAD, EAR, EAR_COLOUR, EAR_GAP, EYE, HEAD, RECEIVER } = await import("/film/web/components/logo/shapes.ts");
  const { pose } = await import("/film/web/lib/logo-motion.ts");

  const [DARK, CREAM, AMBER, GREEN, RED] = ["#2b211b", "#fdf8f1", "#f2b134", "#1f6b4f", "#b8321f"];
  const [W, H] = [1920, 1080];
  const { sin, cos, PI, min, max, abs, exp, floor } = Math;
  const mix = (a, b, k) => a + (b - a) * k;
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
      #stage svg.full { position: absolute; inset: 0; overflow: visible; }
      .big { font-family: var(--font-baloo), var(--font-mukta); font-weight: 700; line-height: 1.02; margin: 0; letter-spacing: -.012em; }
      .type { position: absolute; }
      .type .line { display: block; white-space: pre; }
      .type .mask { display: inline-block; overflow: hidden; vertical-align: top; padding: .1em .04em .12em; margin: -.1em -.04em -.12em; }
      .type .mask span { display: inline-block; white-space: pre; }
      .space { position: absolute; inset: 0; perspective: 2600px; }
      .device { position: absolute; transform-style: preserve-3d; }
      .device .body { position: absolute; inset: 0; background: linear-gradient(135deg, #4a3d34, #17110d 38%, #17110d 64%, #5a4b40); box-sizing: border-box; }
      .device .glass { position: absolute; overflow: hidden; background: ${CREAM}; }
      .device .glass img { position: absolute; left: 0; top: 0; width: 100%; display: block; }
      .device .shine { position: absolute; inset: 0; background: linear-gradient(118deg, rgb(255 255 255 / .16), rgb(255 255 255 / 0) 34%); }
      .tap { position: absolute; border-radius: 50%; background: rgb(242 177 52 / .55); border: 4px solid #fff; box-shadow: 0 4px 16px rgb(0 0 0 / .3); }
      .window .bar { position: absolute; left: 0; right: 0; top: 0; background: #efe6da; display: flex; align-items: center; }
      .window .bar i { width: 17px; height: 17px; border-radius: 50%; margin-left: 13px; }
      .window .bar b { position: absolute; left: 30%; right: 30%; top: 12px; bottom: 12px; border-radius: 20px; background: #fff; color: #6b5c51; font: 600 24px/1 var(--font-mukta); display: grid; place-items: center; }
      .chip { display: inline-block; font-family: var(--font-baloo), var(--font-mukta); font-weight: 700; border-radius: 99px; white-space: nowrap; }
      .paper { position: absolute; background: ${CREAM}; color: ${DARK}; border-radius: 30px; box-shadow: 0 30px 70px rgb(20 10 5 / .34), 0 4px 12px rgb(20 10 5 / .2); }
      .bubble { position: relative; background: #fff; color: ${DARK}; border-radius: 40px; padding: 20px 36px 16px; font-family: var(--font-baloo), var(--font-mukta); font-weight: 600; line-height: 1.16;
        text-wrap: balance; text-align: center; box-shadow: 0 18px 44px rgb(20 10 5 / .28); width: max-content; }
      .bubble::after { content: ""; position: absolute; left: var(--tail); bottom: -26px; border: 16px solid transparent; border-top-color: #fff; margin-left: -16px; }
    </style>`,
  );
  document.body.innerHTML = `<div id="stage"></div>`;

  const svg = (inside) => `<svg class="full" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${inside}</svg>`;
  const at = (x, y, inside, more = "") => `<div style="position:absolute;left:${n(x)}px;top:${n(y)}px;${more}">${inside}</div>`;

  // --- grounds. Light falls from one place, and the corners are darker.

  const ground = (colour, light, x = 50, y = 38) =>
    `<div class="layer" style="background:radial-gradient(circle at ${n(x)}% ${n(y)}%, ${light} 0, ${colour} 62%)"></div><div class="layer" style="background:radial-gradient(ellipse at 50% 45%, transparent 55%, rgb(0 0 0 / .26) 115%)"></div>`;
  const disc = (x, y, r, colour, t = 9) => `<circle cx="${n(x)}" cy="${n(y)}" r="${n(max(0, r * spring(t * 1.3)))}" fill="${colour}"/>`;
  const rays = (x, y, colour, t) =>
    `<g fill="${colour}" transform="rotate(${n(t * 4)} ${x} ${y})">${Array.from({ length: 12 }, (_, i) => `<path d="M${x} ${y}L${x + 2400} ${y - 300}V${y + 300}Z" transform="rotate(${i * 30} ${x} ${y})"/>`).join("")}</g>`;
  const stars = (t, colour = CREAM, tall = 700) =>
    Array.from({ length: 60 }, (_, i) => `<circle cx="${n(chance(i) * W)}" cy="${n(chance(i + 90) * tall)}" r="${n(1.6 + 2.8 * chance(i + 7))}" fill="${colour}" opacity="${n(0.25 + 0.45 * abs(sin(t * 1.3 + i)))}"/>`).join("");
  const petals = (t, many = 26) =>
    Array.from({ length: many }, (_, i) => {
      const near = 0.7 + 1.3 * chance(i + 21);
      const y = ((chance(i) * 1240 + t * 130 * near) % 1240) - 80;
      const x = chance(i + 50) * W + 46 * sin(t * 1.5 + i);
      return `<ellipse cx="${n(x)}" cy="${n(y)}" rx="${n(15 * near)}" ry="${n(7 * near)}" fill="${[AMBER, "#f08a24", RED][i % 3]}" transform="rotate(${n(t * 90 + i * 40)} ${n(x)} ${n(y)})"/>`;
    }).join("");
  const hearts = (x, y, t, many = 6) =>
    Array.from({ length: many }, (_, i) => {
      const age = ((t + i * 0.55) % 3.2) / 3.2;
      if (t + i * 0.55 < 3.2 && t < 3.2 - i * 0.55) return "";
      const size = 2.1 * smooth(age * 4) * (0.7 + 0.5 * chance(i));
      return `<path d="M0 8C-22 -10 -10 -26 0 -13C10 -26 22 -10 0 8Z" fill="${i % 2 ? AMBER : "#e4573d"}" opacity="${n(1 - smooth((age - 0.6) / 0.4))}" transform="translate(${n(x + 150 * sin(i * 2.4 + t * 0.6))} ${n(y - 300 * age)}) scale(${n(size)})"/>`;
    }).join("");
  const waves = (x, y, t, colour = AMBER, k = 1) =>
    [0, 1, 2].map((i) => {
      const on = floor(t * 7) % 3 >= i ? 1 : 0.18;
      return [-1, 1].map((side) => `<path d="M${n(x + side * (170 + i * 40) * k)} ${n(y - (70 + i * 24) * k)}Q${n(x + side * (212 + i * 46) * k)} ${y} ${n(x + side * (170 + i * 40) * k)} ${n(y + (70 + i * 24) * k)}" fill="none" stroke="${colour}" stroke-width="${13 * k}" stroke-linecap="round" opacity="${on}"/>`).join("");
    }).join("");

  /** A window onto a town at night, or in the morning. */
  const town = (x, y, w, h, t, day = 0) => {
    const id = `w${floor(x)}`;
    const sky = day ? "#f8d08c" : "#0d2a3d";
    return `<defs><clipPath id="${id}"><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="22"/></clipPath></defs><rect x="${x - 16}" y="${y - 16}" width="${w + 32}" height="${h + 32}" rx="32" fill="${day ? "#fff3dc" : "#0a1f1a"}"/><g clip-path="url(#${id})"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${sky}"/>
      <circle cx="${x + w * 0.72}" cy="${y + h * (day ? 0.42 : 0.24)}" r="${day ? 74 : 40}" fill="${day ? "#fff0c4" : "#f6e3a6"}"/>
      ${[[0, 0.52, 0.2], [0.17, 0.36, 0.22], [0.4, 0.58, 0.18], [0.57, 0.44, 0.24], [0.8, 0.6, 0.24]].map(([bx, by, bw], b) => `<rect x="${n(x + bx * w)}" y="${n(y + by * h)}" width="${n(bw * w)}" height="${h}" fill="${day ? "#d98b4a" : "#173f4c"}"/>${Array.from({ length: 10 }, (_, i) => `<rect x="${n(x + bx * w + 16 + (i % 2) * bw * w * 0.42)}" y="${n(y + by * h + 22 + floor(i / 2) * 44)}" width="20" height="26" rx="3" fill="${day ? "#fbe0b0" : AMBER}" opacity="${chance(b * 20 + i + floor(t / 1.7)) > 0.4 ? 0.95 : 0.16}"/>`).join("")}`).join("")}
      </g><path d="M${x + w / 2} ${y}V${y + h}M${x} ${y + h / 2}H${x + w}" stroke="${day ? "#fff3dc" : "#0a1f1a"}" stroke-width="12"/>`;
  };
  const lamp = (x, y, on = 1) =>
    `<circle cx="${x}" cy="${y + 40}" r="330" fill="#ffd98a" opacity="${n(0.2 * on)}"/><circle cx="${x}" cy="${y + 40}" r="190" fill="#ffd98a" opacity="${n(0.22 * on)}"/><path d="M${x} ${y - 400}V${y - 30}" stroke="#3a2a20" stroke-width="7"/><path d="M${x - 78} ${y + 44}Q${x - 58} ${y - 40} ${x} ${y - 40}T${x + 78} ${y + 44}Z" fill="${RED}"/><ellipse cx="${x}" cy="${y + 44}" rx="78" ry="13" fill="#ffe7ad"/>`;
  const laptop = (x, y, k = 1, shut = 0) =>
    `<g transform="translate(${x} ${y}) scale(${k})"><path d="M-128 0L${-104 + 4 * shut} ${n(-186 * (1 - shut) - 12)}H${116 - 4 * shut}L128 0Z" fill="#e9dfd2" stroke="${DARK}" stroke-width="7" stroke-linejoin="round"/>${shut < 0.5 ? `<circle cx="4" cy="-98" r="15" fill="${AMBER}"/>` : ""}<rect x="-160" y="-6" width="320" height="22" rx="10" fill="#cfc4b6"/></g>`;

  // --- the string that runs through the whole film

  /** Red and yellow, with a shadow below and light above, so that it looks like a real cord. */
  const string = (d, width = 18, amber = true) => {
    const [core, twist] = amber ? [AMBER, RED] : [RED, AMBER];
    return `<path d="${d}" fill="none" stroke="#000" stroke-opacity=".2" stroke-width="${width}" stroke-linecap="round" transform="translate(0 ${n(width * 0.65)})"/><path d="${d}" fill="none" stroke="${core}" stroke-width="${width}" stroke-linecap="round"/>
      <path d="${d}" fill="none" stroke="${twist}" stroke-width="${width}" stroke-dasharray="${n(width * 0.8)} ${n(width * 1.9)}"/><path d="${d}" fill="none" stroke="#fff" stroke-opacity=".32" stroke-width="${n(width * 0.22)}" stroke-linecap="round" transform="translate(0 ${n(-width * 0.24)})"/>`;
  };
  /** From one point to another: it sags, and it swings with what is said. */
  const cord = ([ax, ay], [bx, by], sag, loud = 0, t = 0) => {
    const points = Array.from({ length: 41 }, (_, i) => {
      const k = i / 40;
      const calm = sin(PI * k);
      const hum = loud * 58 * calm * sin(k * 26 - t * 34) * (0.6 + 0.4 * sin(k * 9 + t * 11));
      return `${n(mix(ax, bx, k))} ${n(mix(ay, by, k) + sag * 4 * k * (1 - k) + hum)}`;
    });
    return `M${points.join("L")}`;
  };

  // --- the people

  /** Their looks. They stand on 0, look to the right, and are about 300 high. */
  const LOOKS = {
    rohan: { skin: "#c07c4c", neck: "#a4683e", top: "#e0853c", fold: "#c96f28", hair: "short", colour: DARK },
    mammi: { skin: "#b3733f", neck: "#96592f", top: RED, fold: "#d9573f", hair: "bun", colour: "#5a5049", grey: true, glasses: true, bindi: true, sari: true },
    papa: { skin: "#a9693c", neck: "#8d542d", top: "#3f72a8", fold: "#315d8c", hair: "short", colour: "#7d746c", moustache: true },
    nani: { skin: "#b97a48", neck: "#99612f", top: "#83436f", fold: "#a35c8d", hair: "bun", colour: "#d8d2ca", glasses: true, bindi: true, sari: true },
    anjali: { skin: "#c98a5c", neck: "#a86c40", top: "#7a5ba6", fold: "#64488c", hair: "long", colour: "#2b1d18" },
    bunty: { skin: "#a96d42", neck: "#8d542d", top: "#2d7c98", fold: "#226379", hair: "short", colour: "#1d1512" },
    kabir: { skin: "#c58455", neck: "#a4683e", top: "#b8321f", fold: "#96281a", hair: "short", colour: "#3a2a20", glasses: true },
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
      receiver: `<path d="M-96 -24C-160 -52 -140 -132 -84 -168" fill="none" stroke="${fold}" stroke-width="42" stroke-linecap="round"/>
        <g transform="rotate(8 -66 -190)"><path d="M-92 -276Q-118 -276 -118 -200T-92 -108H-58Q-48 -108 -48 -118V-146Q-48 -156 -58 -156H-72Q-86 -192 -72 -230H-58Q-48 -230 -48 -240V-266Q-48 -276 -58 -276Z" fill="#8f2616"/><path d="M-98 -262Q-110 -196 -98 -124" fill="none" stroke="#c94b38" stroke-width="7" stroke-linecap="round"/></g><circle cx="-92" cy="-178" r="21" fill="${skin}"/>`,
      wave: `<g transform="rotate(${n(sway)} 100 -60)"><path d="M96 -30Q150 -70 142 -150" fill="none" stroke="${fold}" stroke-width="38" stroke-linecap="round"/><circle cx="142" cy="-176" r="22" fill="${skin}"/></g>`,
      up: `<path d="M92 -26Q150 -40 158 -108" fill="none" stroke="${fold}" stroke-width="40" stroke-linecap="round"/><circle cx="160" cy="-126" r="22" fill="${skin}"/>`,
    };
    return `<g transform="translate(${n(x)} ${n(y)}) scale(${n(size * faces)} ${n(size)})">
      <g transform="translate(0 ${n(breath)})">
        ${HAIR[hair].back ? `<g transform="translate(0 -152) rotate(${n(nod)})" fill="${colour}">${HAIR[hair].back}</g>` : ""}
        <path d="M-122 30C-126 -78 -84 -128 0 -128C84 -128 126 -78 122 30Z" fill="${top}"/>
        <path d="M-122 30C-126 -78 -84 -128 0 -128C-60 -110 -84 -60 -84 30Z" fill="#000" opacity=".1"/>${sari ? `<path d="M-46 -122C-30 -50 40 0 118 22L122 30C126 -78 84 -128 0 -128Z" fill="${fold}"/><path d="M-46 -122C-30 -50 40 0 118 22" fill="none" stroke="${AMBER}" stroke-width="13"/>` : `<path d="M-30 -126Q0 -92 30 -126" fill="none" stroke="${fold}" stroke-width="10"/>`}
        <path d="M-28 -170H28V-126Q0 -98 -28 -126Z" fill="${neck}"/>
        <g transform="translate(0 -152) rotate(${n(nod)})">
          <circle cx="0" cy="-58" r="62" fill="${skin}"/><path d="M-40 -11A62 62 0 0 0 58 -36A74 74 0 0 1 -40 -11Z" fill="${neck}" opacity=".45"/>
          <ellipse cx="-32" cy="-50" rx="11" ry="15" fill="${neck}"/><g fill="#d9573f" opacity=".26"><ellipse cx="-6" cy="-36" rx="13" ry="9"/><ellipse cx="50" cy="-36" rx="9" ry="8"/></g>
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


  // --- type. Every word rises out of its own line.

  /** `lines` is one text or a few. `x` is the left, the middle or the right edge, as `align` says. */
  const type = (lines, x, y, size, t, { colour = CREAM, align = "left", over = 0.055, leaves = 99, style = "", lead = 1.02 } = {}) => {
    if (t < 0) return "";
    const away = smooth((t - leaves) / 0.25);
    if (away >= 1) return "";
    let count = 0;
    const inside = [lines].flat().map((line) => {
      const spans = line.split(" ").map((word) => {
        const k = 1 - (1 - clamp((t - count++ * over) / 0.5)) ** 4;
        const [bare, tint] = word.startsWith("*") ? [word.slice(1), `color:${AMBER};`] : [word, ""];
        return `<span class="mask"><span style="${tint}transform:translateY(${n((1 - k) * 112)}%) rotate(${n((1 - k) * 5)}deg)">${bare.replaceAll("_", " ")}</span></span>`;
      });
      return `<span class="line">${spans.join(" ")}</span>`;
    });
    const move = { left: 0, center: -50, right: -100 }[align];
    return `<p class="big type" style="left:${n(x)}px;top:${n(y)}px;font-size:${size}px;line-height:${lead};color:${colour};text-align:${align};opacity:${n(1 - away)};transform:translate(${move}%, ${n(-30 * away)}px);${style}">${inside.join("")}</p>`;
  };
  /** What somebody says: the words as they were spoken, and below them what they mean. */
  const says = (one, x, y, width, t, { align = "left", colour = CREAM, size = 66 } = {}) => {
    if (!one || t < 0) return "";
    const k = out(t / 0.28);
    const [who, hindi, english] = one;
    const tint = { AI: AMBER, Rohan: "#f7a35c", Mammi: "#ff9d86" }[who];
    return `<div style="position:absolute;left:${n(x)}px;top:${n(y)}px;width:${width}px;text-align:${align};opacity:${n(k)};transform:translateY(${n((1 - k) * 26)}px)">
      <span class="chip" style="font-size:30px;line-height:1;padding:12px 22px 7px;background:${tint};color:${DARK}">${who === "AI" ? "Elefonto" : who}</span>
      <p class="big" style="font-size:${size}px;line-height:1.14;margin:16px 0 0;color:${colour};text-wrap:balance">${hindi}</p>${english ? `<p style="font:500 38px/1.25 var(--font-mukta);margin:12px 0 0;color:${colour};opacity:.86;text-wrap:balance">${english}</p>` : ""}</div>`;
  };
  const bubble = (text, x, y, t, { size = 50, width = 620, tail = 50 } = {}) =>
    t <= 0 ? "" : `<div style="position:absolute;left:${n(x - width / 2)}px;width:${width}px;bottom:${n(H - y)}px;display:flex;justify-content:center;transform-origin:${tail}% 100%;transform:scale(${n(max(0, spring(t * 2.2)))})"><div class="bubble" style="max-width:${width}px;font-size:${size}px;--tail:${tail}%">${text}</div></div>`;

  // --- the phone and the computer

  const tapped = (tap, k) => tap ? `<span class="tap" style="width:${n(78 * k)}px;height:${n(78 * k)}px;margin:${n(-39 * k)}px;left:${n(tap[0] * k)}px;top:${n(tap[1] * k)}px;opacity:${n(1 - tap[2] ** 2)};transform:scale(${n(0.45 + tap[2] * 0.8)})"></span>` : "";
  /** A phone around its middle, `width` wide. `up` is how far its page is scrolled, in its own pixels. */
  const phone = (shot, x, y, width, { rx = 0, ry = 0, rz = 0, up = 0, tall = 790, over = "" } = {}) => {
    const rim = width * 0.032;
    const inner = width - 2 * rim;
    const k = inner / 390;
    const height = 790 * k + 2 * rim;
    const round = width * 0.135;
    const depth = `${n(-ry * 0.9)}px ${n(26 + rx)}px 60px rgb(15 8 4 / .42), ${n(-ry * 2.4)}px ${n(70 + rx * 2)}px 130px rgb(15 8 4 / .3)`;
    return `<div class="space" style="perspective-origin:50% 50%"><div class="device" style="left:${n(x - width / 2)}px;top:${n(y - height / 2)}px;width:${n(width)}px;height:${n(height)}px;transform:rotateX(${n(rx)}deg) rotateY(${n(ry)}deg) rotateZ(${n(rz)}deg)">
      <div class="body" style="border-radius:${n(round)}px;box-shadow:${depth}"></div>
      <div class="glass" style="inset:${n(rim)}px;border-radius:${n(round - rim)}px"><img src="/film/${shot.src}" style="height:${n(tall * k)}px;transform:translateY(${n(-up * k)}px)">${over}${tapped(shot.tap, k)}<div class="shine"></div></div></div></div>`;
  };
  const screen = (src, x, y, width, { rx = 0, ry = 0, rz = 0, url = "www.elefonto.com", pointer, press = -1, next, fade = 0 } = {}) => {
    const bar = 56;
    const k = width / 1440;
    const height = 900 * k + bar;
    const arrow = pointer ? `<svg viewBox="0 0 40 50" style="position:absolute;left:${n(pointer[0] * k)}px;top:${n(pointer[1] * k)}px;width:54px;height:68px;filter:drop-shadow(0 5px 8px rgb(0 0 0 / .4));transform:scale(${press >= 0 && press < 0.16 ? 0.84 : 1})"><path d="M4 3L35 27L21 29L29 45L21 48L14 32L4 41Z" fill="${DARK}" stroke="#fff" stroke-width="3" stroke-linejoin="round"/></svg>` : "";
    const ring = pointer && press >= 0 && press < 0.55 ? tapped([pointer[0], pointer[1], press / 0.55], k) : "";
    return `<div class="space"><div class="device window" style="left:${n(x - width / 2)}px;top:${n(y - height / 2)}px;width:${n(width)}px;height:${n(height)}px;transform:rotateX(${n(rx)}deg) rotateY(${n(ry)}deg) rotateZ(${n(rz)}deg)">
      <div style="position:absolute;inset:0;border-radius:22px;overflow:hidden;background:${CREAM};box-shadow:${n(-ry)}px 40px 110px rgb(15 8 4 / .45), 0 6px 20px rgb(15 8 4 / .25)"><div class="bar" style="height:${bar}px"><i style="background:#e4695b;margin-left:22px"></i><i style="background:${AMBER}"></i><i style="background:#4fa57c"></i><b>${url}</b></div>
      <div style="position:absolute;left:0;top:${bar}px;width:100%;height:${n(900 * k)}px;overflow:hidden"><img src="/film/${src}" style="width:100%;display:block">${next ? `<img src="/film/${next}" style="position:absolute;inset:0;width:100%;opacity:${n(fade)}">` : ""}${ring}${arrow}</div></div></div></div>`;
  };
  const paper = (html, x, y, width, t, turn = 0, style = "") =>
    t <= 0 ? "" : `<div class="paper" style="left:${n(x - width / 2)}px;top:${n(y)}px;width:${width}px;text-align:center;transform:rotate(${n(turn + 5 * exp(-3 * t) * sin(t * 9))}deg) scale(${n(max(0, spring(t * 1.8)))});${style}">${html}</div>`;
  /** A face in a round frame. */
  const face = (who, x, y, r, t, seed = 0) => {
    const k = spring(t * 2);
    if (k <= 0) return "";
    const colour = { mammi: "#f6c3b2", papa: "#a9c9e6", nani: "#e4bfd8", didi: "#a9dcc2", rohan: "#fbd29a", anjali: "#d5c6ec", bunty: "#b4dbe8", kabir: "#f3bdb3" }[who];
    return `<g transform="translate(${n(x)} ${n(y)}) scale(${n(k * (r / 100))})"><clipPath id="f${who}"><circle r="100"/></clipPath><circle r="112" fill="#fff"/><circle r="100" fill="${colour}"/><g clip-path="url(#f${who})">${person(who, -6, 150, 0.86, { t, seed })}</g></g>`;
  };
  /** An old telephone with keys, its receiver on or off. */
  const telephone = (x, y, k, t, { off = 0, rings = 0 } = {}) => {
    const shake = rings ? 3.5 * sin(t * 50) : 0;
    const lift = rings ? -9 * abs(sin(t * 25)) : -150 * off;
    return `<g transform="translate(${n(x + shake)} ${y}) scale(${k})"><ellipse cx="0" cy="146" rx="216" ry="24" fill="#000" opacity=".22"/><path d="M-150 -40Q-160 -76 -124 -76H124Q160 -76 150 -40L196 108Q204 142 168 142H-168Q-204 142 -196 108Z" fill="${RED}"/><path d="M-150 -40Q-160 -76 -124 -76H124Q160 -76 150 -40L154 -28Q0 -56 -154 -28Z" fill="#d9573f"/>
      <rect x="-76" y="-34" width="152" height="156" rx="20" fill="#8f2616"/>${Array.from({ length: 12 }, (_, i) => `<rect x="${-62 + (i % 3) * 44}" y="${-22 + floor(i / 3) * 35}" width="36" height="27" rx="8" fill="${CREAM}"/>`).join("")}
      <g opacity="${off > 0.35 ? 0 : 1}" transform="translate(${n(-30 * off)} ${n(lift)}) rotate(${n(-9 * off)})"><path d="M-196 -92Q-196 -150 -120 -150H120Q196 -150 196 -92V-66Q196 -52 178 -52H128Q110 -52 110 -70V-80Q0 -104 -110 -80V-70Q-110 -52 -128 -52H-178Q-196 -52 -196 -66Z" fill="#8f2616"/><path d="M-186 -100Q-180 -140 -120 -140H120Q180 -140 186 -100" fill="none" stroke="#c94b38" stroke-width="9" stroke-linecap="round"/></g></g>`;
  };
  const sweater = (x, y, k, t) =>
    `<g transform="translate(${n(x)} ${n(y)}) scale(${k}) rotate(${n(3 * sin(t * 2))})"><path d="M-60 -110Q0 -78 60 -110L150 -70L190 90L128 106L104 10V150H-104V10L-128 106L-190 90L-150 -70Z" fill="${RED}" stroke="#8f2616" stroke-width="8" stroke-linejoin="round"/>
      <path d="M-104 30L-78 4L-52 30L-26 4L0 30L26 4L52 30L78 4L104 30" fill="none" stroke="${AMBER}" stroke-width="13"/><path d="M-100 84H100M-104 128H104" stroke="${CREAM}" stroke-width="8" stroke-dasharray="10 12"/></g>`;
  const halwa = (x, y, k, t) =>
    `<g transform="translate(${n(x)} ${n(y)}) scale(${n(k)})">${[-44, 0, 44].map((dx, i) => `<path d="M${dx} -92q${n(22 * sin(t * 3 + i))} -34 0 -64t0 -58" fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" opacity="${n(0.35 + 0.25 * sin(t * 4 + i))}"/>`).join("")}<path d="M-112 -10Q-90 -84 0 -84T112 -10Z" fill="#e8702a"/>${[[-50, -40], [-14, -62], [26, -44], [60, -26], [-74, -20], [4, -30]].map(([dx, dy], i) => `<ellipse cx="${dx}" cy="${dy}" rx="13" ry="7" fill="${i % 2 ? "#f7e6c4" : "#9ac36a"}" transform="rotate(${i * 40} ${dx} ${dy})"/>`).join("")}<path d="M-140 -14H140Q124 74 0 74T-140 -14Z" fill="${CREAM}"/><path d="M-134 8H134" stroke="${GREEN}" stroke-width="9"/></g>`;
  const word = (k, t, from, colour = CREAM) => {
    const thread = `M${THREAD.from} ${THREAD.y}C${THREAD.from + THREAD.lean} ${THREAD.y + THREAD.sag} ${THREAD.to - THREAD.lean} ${THREAD.y + THREAD.sag} ${THREAD.to} ${THREAD.y}`;
    const hangs = out((t - from - 0.55) / 0.5);
    return `${LETTERS.map(({ d, mid }, i) => { const s = spring((t - from - i * 0.055) * 2); return `<path d="${d}" fill="${colour}" transform="translate(${mid} 0) scale(${n(max(0, s))}) translate(${-mid} ${n((1 - s) * -30)})"/>`; }).join("")}<g stroke-linecap="round" fill="none" stroke-width="${THREAD.width}"><path d="${thread}" stroke="${AMBER}" stroke-dasharray="${n(176.1 * hangs)} 400" opacity="${hangs ? 1 : 0}"/>${hangs === 1 ? `<path d="${thread}" stroke="${RED}" stroke-linecap="butt" stroke-dasharray="6 23" stroke-dashoffset="-14"/>` : ""}</g>`;
  };
  /** The whole thing seen from nearer: `x`, `y` stays where it is. */
  const camera = (inside, x, y, k) => `<div class="layer" style="transform-origin:${n(x)}px ${n(y)}px;transform:scale(${k.toFixed(4)})">${inside}</div>`;

  // --- the scenes

  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  /** The two of them in their two rooms. `day` turns the evening into a morning. */
  const rooms = ({ t, him, her, day = 0, apart = 1, shut = 0, table = true }) => {
    const [left, right] = day ? ["#e2873c", "#f0a83e"] : ["#17403a", "#7a3b2b"];
    const [nearL, nearR] = day ? ["#f0a257", "#f8c568"] : ["#24584f", "#a5543a"];
    const seam = apart > 0.03 ? `<path d="M1021 -10L899 1090" stroke="${CREAM}" stroke-width="${n(16 * apart)}"/>` : "";
    return `<div class="layer" style="background:radial-gradient(circle at 40% 40%, ${nearL}, ${left} 60%)"></div><div class="layer" style="clip-path:polygon(1020px 0, 100% 0, 100% 100%, 900px 100%);background:radial-gradient(circle at 76% 36%, ${nearR}, ${right} 60%)"></div>
      ${svg(`${town(96, 190, 310, 370, t, day)}${lamp(1660, 210, day ? 0.3 : 1)}${seam}
        ${person("rohan", 560, 1010, 2.05, { t, ...him })}${person("mammi", 1400, 1010, 2.05, { faces: -1, t, seed: 2, ...her })}
        ${table ? `<path d="M-10 960H920L904 1090H-10Z" fill="${day ? "#a85a24" : "#0e2c26"}"/><path d="M914 960H1930V1090H899Z" fill="${day ? "#b8712a" : "#4f2318"}"/>${laptop(700, 966, 1.25, shut)}` : ""}`)}`;
  };

  const SCENES = {
    tomorrow: ({ t, c }) => {
      const step = c.flips.filter((one) => t >= one).length;
      const last = c.flips[step - 1] ?? 0;
      const today = DAYS[step % 7];
      const k = out((t - last) / 0.16);
      const near = 1 + 0.05 * smooth(t / c.end);
      const sinks = smooth((t - c.word) / 0.5);
      const stamp = (i) => clamp((t - c.word - i * 0.11) / 0.2);
      const look = { smile: mix(0.7, -0.7, smooth(t / (c.word + 0.4))), tilt: mix(0, 14, smooth(t / c.word)) };
      return `${camera(rooms({ t, him: { ...look, look: 3 }, her: { smile: mix(0.6, -0.4, smooth(t / c.word)), tilt: mix(-4, 10, smooth(t / c.word)) } }) + svg(`<g transform="translate(1160 948)"><rect x="-66" y="-14" width="132" height="20" rx="9" fill="${DARK}"/></g>`), 960, 700, near)}
        <div class="layer" style="background:#0b1f1a;opacity:${n(0.72 * sinks)}"></div>
        ${type("You mean to call her.", 960, 84, 116, t - c.mean, { align: "center", leaves: c.every - c.mean - 0.15 })}
        ${type("Every single day.", 960, 84, 116, t - c.every, { align: "center", leaves: c.word - c.every - 0.1 })}
        ${t < c.word ? `<div class="paper" style="left:850px;top:560px;width:220px;height:232px;overflow:hidden;text-align:center;opacity:${n(smooth((t - 0.2) / 0.3))}"><div style="height:58px;background:${RED}"></div><p class="big" style="font-size:92px;padding-top:36px;transform:translateY(${n((1 - k) * -70)}px);opacity:${n(k)}">${today}</p></div>` : ""}
        ${t < c.word ? bubble("I’ll call her tomorrow.", 560, 478, t - c.thinks, { size: 48, width: 520, tail: 58 }) : ""}
        ${[0, 1, 2, 3, 4].map((i) => stamp(i) ? `<p class="big" style="position:absolute;left:0;right:0;top:${n(20 + i * 196)}px;text-align:center;font-size:236px;color:${i === 2 ? AMBER : CREAM};opacity:${n(stamp(i) * [0.1, 0.24, 1, 0.24, 0.1][i])};transform:scale(${n(1.25 - 0.25 * out(stamp(i)))}) translateX(${n((i - 2) * 30 * sin(t * 0.8))}px)">tomorrow</p>` : "").join("")}`;
    },

    hello: ({ t, c }) => {
      const k = 3.15;
      return `${ground("#174f3c", "#2c8262", 50, 40)}${svg(`${disc(960, 470, 470, "#2f8a66", t)}${petals(t, 34)}<g transform="translate(${960 - 197 * k} 500) scale(${k})">${word(k, t, 0.1)}</g>${elephant(1480, 1080 + 380 * (1 - spring(t * 1.3 - 0.4)), 4.7, { t, state: "welcome", ground: "#1c5a45" })}`)}
        ${type("Call the ones you *miss.", 790, 800, 112, t - c.line, { align: "center" })}`;
    },

    setup: (now) => {
      const { t, c, home, shot, press } = now;
      const comes = spring(t * 0.95);
      const goes = smooth((t - c.phone + 0.1) / 0.5);
      const move = smooth((t - 0.45) / 0.75);
      const pointer = [mix(1330, press[0], move), mix(820, press[1], move) - 120 * sin(PI * move) * 0.5];
      const near = 1 + 0.3 * smooth((t - 0.7) / 1.0);
      const enters = spring((t - c.phone) * 1.1);
      return `${ground("#e39a25", "#f8c860", 40, 40)}${svg(rays(960, 600, "rgb(255 255 255 / .07)", t))}
        ${goes < 1 ? `<div class="layer" style="opacity:${n(1 - goes)};transform:translate(${n(-1300 * goes)}px, 0)">${camera(screen(home, 960, mix(1500, 590, comes), 1380, { rx: mix(28, 7, smooth(t / 1.4)), ry: mix(-16, -5, smooth(t / 1.6)), pointer, press: t - c.press }), 960 + (press[0] - 720) * 0.95, 780, near)}</div>` : ""}
        ${t < c.phone ? "" : `${phone(shot, mix(2300, 1430, enters), 560, 470, { ry: mix(-50, -13, enters), rx: 4, rz: 1.5 })}
          ${type(["Bring in", "your", "contacts."], 110, 120, 160, t - c.phone - 0.1, { colour: DARK })}
          ${svg(`${string(cord([-30, 760], [1160, 720], 120 + 12 * sin(t * 2)), 16, false)}${[["didi", 170, 845], ["mammi", 420, 895], ["nani", 670, 905], ["papa", 920, 865]].map(([who, x, y], i) => face(who, x, y, 104, t - c.added[i], i)).join("")}`)}`}`;
    },

    elephant: (now) => {
      const { t, c, shot, talk, said } = now;
      const opens = smooth((t - c.tap - 0.15) / 0.7);
      const pops = spring((t - c.tap - 0.25) * 1.25);
      const done = t - c.done;
      const nine = t - c.nine;
      const width = mix(480, 640, opens);
      const y = mix(590, 330, opens);
      return `${ground("#155140", "#2a8263", 62, 45)}${svg(`${disc(1520, 620, 430 * opens, "#27795d", t - c.tap)}${stars(t, AMBER, 900)}`)}
        ${phone(shot, 960, y, width, { ry: mix(-14, 0, opens), rx: mix(6, 2, opens) })}
        ${svg(`${person("rohan", mix(-260, 300, spring(t * 1.1)), 1100, 2.0, { t, talk: talk.Rohan, smile: 1, look: 5, arm: nine > 0 && t > c.yes ? "up" : undefined })}
          ${elephant(1310, 1085 + 620 * (1 - pops), 5.4, { t, state: talk.AI > 0.08 ? "hello" : "company", ground: "#27795d" })}`)}
        ${t < c.tap + 0.5 ? type(["Your *Elefonto", "assistant."], 1240, 150, 104, t - 0.25, { leaves: c.tap - 0.05 }) + type(["On web and mobile."], 1244, 390, 62, t - 1.3, { leaves: c.tap - 1.1 }) : ""}
        ${said?.[0] === "Rohan" ? bubble(said[1], 380, 500, t - said[3], { size: 50, width: 560, tail: 42 }) : ""}
        ${done > 0 && t < c.who ? paper(`<p class="big" style="font-size:54px;color:${CREAM};background:${RED};border-radius:30px 30px 0 0;padding:20px 0 8px">Sunday</p><p class="big" style="font-size:112px;padding-top:26px">7 PM</p><p class="big" style="font-size:54px;font-weight:600;padding:6px 0 26px">Call Papa</p>`, 1600, 90, 400, done, 4) : ""}
        ${nine > 0 && t < c.yes + 0.2 ? `<div style="position:absolute;left:1560px;top:70px;transform:translateX(-50%) scale(${n(max(0, spring(nine * 1.8)))}) rotate(-3deg);text-align:center;color:${CREAM}"><p class="big" style="font-size:290px;line-height:.86;color:${AMBER}">9</p><p class="big" style="font-size:74px">days ago</p></div>` : ""}`;
    },

    link: (now) => {
      const { t, c, shot, talk, said } = now;
      const comes = spring(t * 1.1);
      const pops = spring((t - c.answers - 0.1) * 1.3);
      const near = 1 + 0.05 * smooth((t - c.answers) / 6);
      return camera(`${ground("#b9522c", "#e98d4f", 66, 40)}${svg(`${disc(1500, 560, 430, "#ec9a5f", t)}${lamp(1790, 150, 0.7)}${person("mammi", mix(2300, 1530, comes), 1110, 2.35, { faces: -1, t, seed: 2, talk: talk.Mammi, smile: t > c.answers ? 1 : 0.5, look: 4, tilt: t > c.answers ? 0 : 8 })}`)}
        ${phone(shot, 960, mix(1500, 545, spring(t * 1.2 - 0.1)), 460, { ry: 11, rx: 3, rz: -1.5 })}
        ${svg(t > c.answers ? elephant(590, 1085 + 400 * (1 - pops), 3.0, { t, state: talk.AI > 0.08 ? "hello" : "company", ground: "#b9522c" }) : "")}
        ${type(["No app.", "Just a", "link."], 120, 170, 168, t - 0.25, { leaves: c.answers - 0.5 })}
        ${said ? says(said, 100, 130, 620, t - said[3], { size: 62 }) : ""}`, 960, 560, near);
    },

    join: (now) => {
      const { t, c, shot, said, talk } = now;
      const comes = spring(t * 1.5);
      return `${ground("#164a3a", "#2c8867", 34, 40)}${svg(`${town(120, 110, 380, 420, 4 + t)}${person("rohan", mix(100, 430, comes), 1110, 2.35, { t, seed: 1, smile: 1, look: 5, tilt: t > c.press ? -3 : 5, arm: t > c.press ? "up" : undefined })}`)}
        ${phone(shot, 1010, mix(1300, 550, comes), 480, { ry: -11, rx: 3, rz: 1.5 })}
        ${type(["She’s", "free!"], 1330, 180, 190, t - 0.15)}${said ? says(said, 1335, 640, 540, t - said[3], { size: 50 }) : ""}`;
    },

    together: (now) => {
      const { t, c, talk, said } = now;
      const gone = smooth((t - c.leaves) / 0.8);
      const tight = spring((t - c.leaves - 0.35) * 1.1);
      const apart = 1 - smooth((t - c.leaves - 0.2) / 0.9);
      const loud = max(talk.Rohan, talk.Mammi);
      const on = said?.[0] === "Mammi" ? 1150 : said ? 770 : 960;
      const sag = mix(420, 46, clamp(tight, 0, 1.15));
      const line = cord([712, 640], [1248, 640], sag, tight > 0.5 ? loud : 0, t);
      const grip = [960, 640 + sag];
      return `${camera(`${rooms({ t, apart, table: false, him: { talk: talk.Rohan, smile: 1, arm: "phone" }, her: { talk: talk.Mammi, smile: 1, arm: "phone" } })}
        ${svg(`${string(line, 19)}${gone < 1 ? elephant(grip[0] - 170, grip[1] + 215 + 700 * gone, 3.4, { t, state: gone > 0 ? "goodbye" : "hello", ground: "#4a4034" }) : ""}${t > c.leaves + 1 ? hearts(960, 560, t - c.leaves - 1, 7) : ""}`)}`, mix(960, on, 0.75), 620, 1 + 0.045 * smooth((t - c.leaves) / 4))}
        <div class="layer" style="background:linear-gradient(transparent 62%, rgb(12 6 3 / .74) 92%)"></div>
        ${type("The AI leaves.", 960, 80, 132, t - c.leaves, { align: "center", leaves: c.two - c.leaves - 0.1 })}${type("Just the *two of you.", 960, 80, 132, t - c.two, { align: "center", leaves: c.hello - c.two + 0.3 })}
        ${said ? says(said, 210, 800, 1500, t - said[3], { align: "center", size: 78 }) : ""}`;
    },

    cannot: (now) => {
      const { t, c, shot } = now;
      const comes = spring(t * 1.4);
      return `${ground("#4a2a52", "#7e4e86", 34, 40)}${svg(`${town(120, 100, 400, 420, 9 + t)}${person("rohan", 470, 1010, 2.1, { t, smile: 0, tilt: 8, look: 5 })}<path d="M-10 960H1930V1090H-10Z" fill="#33183a"/>${laptop(300, 966, 1.35)}`)}
        ${phone(shot, 1050, mix(1400, 545, comes), 480, { ry: -10, rx: 3, rz: 1.5 })}
        ${type(["Can’t talk", "right", "now?"], 1370, 200, 128, t - 0.1)}`;
    },

    company: (now) => {
      const { t, c, talk, said } = now;
      const she = person("mammi", mix(1900, 1490, spring(t * 1.3)), 1110, 2.5, { faces: -1, t, seed: 2, talk: talk.Mammi, smile: 1, arm: "phone", tilt: t > c.secret && t < c.promise ? 9 : 0 });
      const sweet = spring((t - c.halwa - 0.55) * 1.6) * (1 - smooth((t - c.secret + 0.25) / 0.25));
      const knit = spring((t - c.secret - 1.6) * 1.6);
      return camera(`${ground("#5b3560", "#8d5a94", 62, 42)}${svg(`${disc(1470, 560, 450, "#8d5a94", t)}${lamp(1790, 150, 0.6)}${she}${string(cord([770, 830], [1250, 700], 150, max(talk.AI, talk.Mammi) * 0.6, t), 15)}
        ${elephant(520, 1090 + 300 * (1 - spring(t * 1.5)), 4.3, { t, state: talk.AI > 0.08 ? "hello" : "company", ground: "#5b3560" })}${sweet > 0.01 ? halwa(1010, 520, 1.25 * sweet, t) : ""}${knit > 0.01 ? sweater(1010, 440, 0.95 * knit, t) : ""}`)}
        ${t < c.first ? type("Elefonto keeps Mammi company.", 100, 110, 96, t - 0.1, { leaves: c.first - 0.35 }) : ""}
        ${said ? says(said, 100, 110, said[0] === "AI" ? 820 : 800, t - said[3], { size: 66 }) : ""}`, 960, 600, 1 + 0.05 * smooth(t / c.end));
    },

    recap: (now) => {
      const { t, c, recap } = now;
      const near = smooth((t - 0.5) / 0.9);
      const up = 210 * smooth((t - c.mood + 0.3) / 0.7);
      const mark = (from) => out((t - from) / 0.35);
      const band = (from, y, height, till) => { const k = mark(from) * (1 - smooth((t - till) / 0.3)); return k > 0 ? `<div style="position:absolute;left:2%;top:${n((y - up) * now.k)}px;width:${n(96 * k)}%;height:${n(height * now.k)}px;border-radius:16px;background:${AMBER};mix-blend-mode:multiply;opacity:.62"></div>` : ""; };
      now.k = (620 - 2 * 620 * 0.032) / 390;
      return `${ground("#e09a24", "#fbd070", 64, 44)}${svg(`${rays(1320, 560, "rgb(255 255 255 / .09)", t)}`)}
        ${phone({ src: recap }, mix(1200, 1330, near), mix(700, 600, near), 620, { ry: mix(-24, -8, near), rx: 4, rz: 1.5, up, tall: 1030, over: band(c.mood, 284, 100, c.ask) + band(c.ask, 399, 98, 99) })}
        ${type(["You get", "a recap."], 120, 130, 156, t - 0.1, { colour: DARK })}
        ${t > c.mood ? type("How she is.", 124, 520, 92, t - c.mood, { colour: "#8f2616" }) : ""}${t > c.ask ? type(["What to ask", "next time."], 124, 640, 92, t - c.ask, { colour: GREEN }) : ""}`;
    },

    secret: ({ t }) => `${ground("#6d2f45", "#a8536f", 50, 46)}${svg(`${rays(960, 560, "rgb(255 255 255 / .05)", t)}${sweater(960, 560, 2.0 * spring(t * 1.8), t)}
        ${person("rohan", 290, 1110, 1.95, { t, smile: 0.1, tilt: -6, look: 6 })}${person("mammi", 1630, 1110, 1.95, { faces: -1, t, seed: 2, smile: 1 })}`)}
        ${type("The sweater?", 960, 70, 128, t - 0.05, { align: "center" })}`,

    ears: ({ t, c }) => {
      // The sweater stays where it was, and he steps in front of it.
      const steps = spring(t * 1.5);
      const hears = t < c.memory ? 1 : 0;
      const knows = t >= c.memory && t < c.keeps;
      const kept = t - c.keeps;
      const thought = (i, art) => { const k = spring((t - c.memory - 0.35 - i * 0.28) * 1.8) * (1 - smooth((t - c.keeps + 0.05) / 0.25)); const [x, y] = [[1270, 390], [1560, 580], [1290, 800]][i]; return k <= 0.01 ? "" : `<g transform="translate(${x} ${n(y + 8 * sin(t * 2 + i))}) scale(${n(k)})"><circle r="128" fill="#f8d79c"/>${art}</g>`; };
      const size = 7.6 + 0.35 * smooth(t / c.end);
      return `${ground("#6d2f45", "#a8536f", 50, 46)}${svg(`${rays(960, 560, "rgb(255 255 255 / .05)", t)}
        ${kept > 0 ? sweater(560, mix(330, 760, smooth((kept - 0.35) / 0.4)), 1.5 * spring(kept * 2.4) * (1 - smooth((kept - 0.68) / 0.12)), t) : ""}
        ${elephant(180, 1130 + 900 * (1 - steps), size, { t, state: hears ? "hello" : "calm", ground: "#a8536f" })}
        ${hears ? [0, 1, 2].map((i) => { const k = ((t * 0.9 + i / 3) % 1); return `<path d="M${n(1500 - 420 * k)} ${n(620 - 150 * (1.2 - k * 0.6))}Q${n(1560 - 420 * k)} 620 ${n(1500 - 420 * k)} ${n(620 + 150 * (1.2 - k * 0.6))}" fill="none" stroke="${AMBER}" stroke-width="20" stroke-linecap="round" opacity="${n(sin(PI * k))}"/>`; }).join("") : ""}
        ${thought(0, halwa(0, 10, 0.62, t))}${thought(1, `<g transform="scale(5.2) translate(-12 -12)"><path d="M12 21C5 15 2 11.5 2 7.8A5 5 0 0 1 12 6A5 5 0 0 1 22 7.8C22 11.5 19 15 12 21Z" fill="${RED}"/></g>`)}${thought(2, `<rect x="-66" y="-70" width="132" height="132" rx="18" fill="#fff" stroke="${DARK}" stroke-width="5"/><path d="M-66 -34V-52a18 18 0 0 1 18 -18H48a18 18 0 0 1 18 18V-34Z" fill="${RED}"/><text y="36" text-anchor="middle" style="font:700 58px var(--font-baloo);fill:${DARK}">Sun</text>`)}`)}
        ${type(["Big ears,", "to *listen."], 1240, 90, 128, t - 0.12, { leaves: c.memory - 0.1 })}
        ${type(["A big *memory."], 960, 60, 136, t - c.memory, { align: "center", leaves: c.keeps - c.memory - 0.2 })}
        ${type(["An elephant", "can keep", "a *secret."], 1080, 300, 150, kept)}`;
    },

    line: (now) => {
      const { t, c, digits, off, on, shot, ring } = now;
      const calls = smooth((t - c.switch + 0.1) / 0.5); // the telephone and the number make room
      const called = t - c.calls;
      const turn = smooth((t - c.press + 0.35) / 0.45);
      const shown = digits.slice(0, max(0, floor((t - c.number) * 26)));
      const rings = t > c.rings && t < c.answers;
      const enters = spring((t - c.switch - 0.05) * 1.3);
      const holds = called > 0.45 && (turn < 0.5 || t > c.answers);
      const lit = (from, y, tall, till = 99) => { const k = out((t - from) / 0.35) * (1 - smooth((t - till) / 0.2)); return k > 0 ? `<div style="position:absolute;left:2%;top:${y}%;width:${n(96 * k)}%;height:${tall}%;border-radius:18px;background:${AMBER};mix-blend-mode:multiply;opacity:.6"></div>` : ""; };
      const seen = turn > 0.5 ? ring : called > 0.35 ? shot : t > c.on ? on : { ...off, tap: t > c.on - 0.1 ? [56, 299, clamp((t - c.on + 0.1) / 0.3)] : undefined };
      const curl = ([ax, ay], [bx, by], at) => `M${Array.from({ length: 121 }, (_, i) => { const k = i / 120; return `${n(mix(ax, bx, k) + 15 * cos(k * 110))} ${n(mix(ay, by, k) + 330 * k * (1 - k) + 19 * sin(k * 110) + 4 * sin(at * 3 + k * 6))}`; }).join("L")}`;
      return `${ground("#154458", "#2d7c98", 40, 42)}${svg(`${disc(620, 620, 480, "#27708b", t)}
          ${called > 0 ? person("mammi", mix(-300, 330, spring(called * 1.3)), 1110, 1.95, { t, seed: 2, smile: 1, arm: holds ? "receiver" : undefined, look: 4 }) : ""}${holds ? `<path d="${curl([225, 905], [745, 900], t)}" fill="none" stroke="#8f2616" stroke-width="11" stroke-linecap="round"/>` : ""}
          ${string(cord([mix(960, 860, calls) + 150, 930], [2000, 760], 130, 0.12 + (rings ? 0.35 : 0), t), 17)}
          ${telephone(mix(560, 850, calls), mix(850, 900, calls), mix(1.75, 1.15, calls), t, { off: holds ? 1 : 0, rings })}${rings ? waves(850, 830, t, AMBER, 1.5) : ""}`)}
        ${type(["No internet?"], 110, 110, 150, t - 0.1, { leaves: c.switch - 0.2 })}${type(["Switch it on", "in *Settings."], 120, 380, 118, t - c.switch, { leaves: c.calls - c.switch - 0.15 })}
        <div style="position:absolute;left:${n(mix(1010, 120, calls))}px;top:${n(mix(430, 90, calls))}px;transform-origin:0 0;transform:scale(${n(mix(1, 0.9, calls))});opacity:${n(smooth((t - c.number) / 0.15) * (1 - turn))}"><p style="font:600 42px/1 var(--font-mukta);color:${CREAM};margin:0 0 12px;opacity:.85">Ring Elefonto</p><p class="big" style="font-size:96px;color:${AMBER};white-space:pre;letter-spacing:.01em">${shown}</p></div>
        ${calls > 0 ? phone(seen, mix(2400, 1500, enters), mix(560, 500, turn), mix(500, 600, turn), { over: turn > 0.5 ? lit(c.rings, 56.6, 13.4) : called > 0.35 ? "" : t > c.on ? lit(c.on + 0.15, 66.2, 7.6) : lit(c.switch + 0.35, 35, 9), ry: -12 + 180 * (turn > 0.5 ? turn - 1 : turn), rx: 3, rz: 1.5 }) : ""}
        ${t > c.press - 0.1 ? type(["Or it rings", "*her.*".replace(/\*$/, "")], 110, 90, 140, t - c.press + 0.05) : ""}
        <p style="position:absolute;left:50%;bottom:20px;transform:translateX(-50%);margin:0;padding:12px 26px 9px;border-radius:30px;background:rgb(10 32 42 / .82);font:500 28px/1 var(--font-mukta);color:${CREAM}">Works once you switch it on in Settings. Open to invited accounts for now.</p>`;
    },

    circles: (now) => {
      const { t, c, shot } = now;
      const comes = spring(t * 1.2);
      const group = (i, name, x, colour, people) => { const since = t - c.kinds[i]; const k = spring(since * 1.7); return since <= 0 ? "" : `<g transform="translate(${x} 770) scale(${n(k)})"><circle r="186" fill="${colour}"/><circle r="186" fill="none" stroke="${CREAM}" stroke-width="7" stroke-dasharray="3 17" stroke-linecap="round" transform="rotate(${n(t * 14)})"/></g>${people.map((who, one) => { const a = -PI / 2 + (one * 2 * PI) / people.length; return face(who, x + 88 * cos(a), 764 + 84 * sin(a), 68, since - 0.12 - one * 0.09, one); }).join("")}<text x="${x}" y="1030" text-anchor="middle" opacity="${n(clamp(since * 5))}" style="font:700 60px var(--font-baloo);fill:${CREAM}">${name}</text>`; };
      return `${ground("#1c6650", "#37a07c", 60, 40)}${svg(`${group(0, "Family", 240, "#d9573f", ["mammi", "papa", "nani", "didi"])}${group(1, "Friends", 660, "#2d7c98", ["anjali", "bunty", "kabir"])}${group(2, "Club", 1080, "#d08a1d", ["bunty", "rohan", "anjali"])}`)}
        ${phone(shot, mix(2400, 1580, comes), 555, 500, { ry: mix(-50, -12, comes), rx: 3, rz: 1.5 })}
        ${type(["A circle for", "everyone you *love."], 100, 110, 142, t - 0.1)}`;
    },

    plan: (now) => {
      const { t, c, plan, calendar } = now;
      const comes = spring(t * 1.1);
      const fade = smooth((t - c.calendar) / 0.35);
      return `${ground("#1c6650", "#37a07c", 60, 40)}${screen(plan, mix(2700, 1285, comes), 570, 1160, { ry: mix(-40, -15, comes), rx: 6, rz: 1, next: calendar, fade })}
        ${type(["One plan.", "The whole", "*family."], 90, 150, 122, t - 0.1)}
        ${svg([["rohan", 150], ["mammi", 330], ["papa", 510], ["didi", 240], ["nani", 420]].map(([who, x], i) => face(who, x + 2, i < 3 ? 735 : 918, 86, t - 0.35 - i * 0.12, i)).join(""))}`;
    },

    eleven: ({ t, c }) => {
      const GREETINGS = ["নমস্কার", "வணக்கம்", "Hello", "నమస్కారం", "नमस्ते", "ਸਤ ਸ੍ਰੀ ਅਕਾਲ", "ನಮಸ್ಕಾರ", "નમસ્તે", "ନମସ୍କାର", "നമസ്കാരം", "नमस्कार"];
      const INKS = [RED, GREEN, "#83436f", "#2d6f8c", "#b4690e"];
      const flies = 2.7;
      // They go to and fro between the two, over the elephant, each on its own way.
      const words = GREETINGS.map((word, i) => {
        const k = (t - 0.25 - i * 0.27) / flies;
        const round = k % 1.2; // four on each way, one after the other
        if (round < 0 || round > 1) return "";
        const way = i % 3;
        const back = way === 1;
        const x = mix(400, 1520, back ? 1 - round : round);
        const y = [540, 585, 630][way] - [330, 200, 60][way] * sin(PI * round) + 8 * sin(t * 3 + i);
        const size = smooth(min(round, 1 - round) * 7);
        return `<div style="position:absolute;left:${n(x)}px;top:${n(y)}px;transform:translate(-50%, -50%) rotate(${n((back ? -1 : 1) * mix(-9, 9, round))}deg) scale(${n(size)});white-space:nowrap;border-radius:60px;padding:16px 32px 10px;background:${CREAM};box-shadow:0 14px 30px rgb(10 40 60 / .28);font:700 54px/1.2 var(--font-baloo), var(--font-mukta), sans-serif;color:${INKS[i % 5]}">${word}</div>`;
      }).join("");
      const big = t - c.eleven;
      return `${ground("#2b7f9e", "#7cc4dc", 50, 40)}${svg(`${disc(960, 700, 400, "#8fd0e4", t)}${string(cord([520, 700], [1400, 700], 240, 0.3, t), 18)}
        ${person("didi", 290, 1110, 2.05, { t, talk: max(0, sin(t * 13)) * 0.7, arm: "phone" })}${person("papa", 1630, 1110, 2.05, { faces: -1, t, seed: 1, smile: 1, talk: max(0, sin(t * 11 + 2)) * 0.6, arm: "phone" })}
        ${elephant(750, 1125, 4.2, { t, state: "hello", ground: "#8fd0e4" })}`)}${words}
        ${type("Live translation", 960, 50, 112, t - 0.1, { align: "center", colour: DARK, leaves: c.eleven - 0.1 })}
        ${big > 0 ? `<div style="position:absolute;left:0;right:0;top:34px;text-align:center;transform:scale(${n(max(0, spring(big * 1.9)))})"><p class="big" style="font-size:150px;color:${DARK}">11 languages</p></div>` : ""}`;
    },

    control: ({ t, c }) => {
      const CARDS = [
        [c.kept, "You choose", "what’s kept", GREEN, '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="3"/><circle cx="8" cy="17" r="3"/>'],
        [c.hours, "Your phone,", "your hours", "#2d6f8c", '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>'],
        [c.stop, "“Stop”", "means stop", RED, '<path d="M8 3h8l5 5v8l-5 5H8l-5 -5V8Z"/><path d="M8 12h8"/>'],
        [c.delete, "Delete", "everything", "#6b3a63", '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1 -13M10 11v5M14 11v5"/>'],
      ];
      return `${ground("#123c2e", "#246b52", 26, 40)}${svg(`${stars(t, AMBER, 1000)}${elephant(130, 1130 + 700 * (1 - spring(t * 1.3)), 4.4, { t, state: "calm", ground: "#1f5e48" })}`)}
        ${type(["Your", "conversations."], 100, 90, 112, t - 0.12, { lead: 0.96 })}${type(["Your memories."], 100, 318, 112, t - c.memories)}${type(["*Your *control.", "*Always."], 100, 446, 112, t - c.always, { lead: 0.96 })}
        ${CARDS.map(([when, one, two, colour, icon], i) => { const k = t - when; return k <= 0 ? "" : `<div class="paper" style="left:${[960, 1410][i % 2]}px;top:${[110, 575][floor(i / 2)]}px;width:410px;height:415px;border-radius:44px;text-align:center;transform:scale(${n(max(0, spring(k * 1.9)))}) rotate(${n([-1.5, 1.2, 1.2, -1.2][i])}deg)"><svg viewBox="0 0 24 24" style="width:136px;height:136px;margin:44px auto 18px;display:block;fill:none;stroke:${colour};stroke-width:2;stroke-linecap:round;stroke-linejoin:round">${icon}</svg><p class="big" style="font-size:66px;line-height:1.06;color:${DARK}">${one}<br>${two}</p></div>`; }).join("")}`;
    },

    android: ({ t, c, shot }) => {
      const comes = spring(t * 1.2);
      const opens = smooth((t - c.opens - 0.08) / 0.35);
      const ROBOT = "M17.523 15.3414c-.5511 0-.9993-.4486-.9993-.9997s.4483-.9993.9993-.9993c.5511 0 .9993.4483.9993.9993.0001.5511-.4482.9997-.9993.9997m-11.046 0c-.5511 0-.9993-.4486-.9993-.9997s.4482-.9993.9993-.9993c.5511 0 .9993.4483.9993.9993 0 .5511-.4483.9997-.9993.9997m11.4045-6.02l1.9973-3.4592a.416.416 0 00-.1521-.5676.416.416 0 00-.5676.1521l-2.0223 3.503C15.5902 8.2439 13.8533 7.8508 12 7.8508s-3.5902.3931-5.1367 1.0989L4.841 5.4467a.4161.4161 0 00-.5677-.1521.4157.4157 0 00-.1521.5676l1.9973 3.4592C2.6889 11.1867.3432 14.6589 0 18.761h24c-.3435-4.1021-2.6892-7.5743-6.1185-9.4396";
      const icon = `<div style="position:absolute;inset:0;background:linear-gradient(160deg, #1f6b4f, #0f3528);opacity:${n(1 - smooth((opens - 0.5) * 2))}"><div style="position:absolute;left:50%;top:40%;width:190px;margin-left:-95px;text-align:center;transform:scale(${n(spring((t - 0.35) * 1.7) * (1 + 4 * opens))})"><img src="/film/shots/icon.png" style="width:190px;border-radius:44px;display:block;box-shadow:0 16px 34px rgb(0 0 0 / .4)"><p style="font:600 38px/1 var(--font-mukta);color:${CREAM};margin:20px 0 0">Elefonto</p></div></div>`;
      return `${ground("#e39a25", "#f8c860", 66, 44)}${svg(rays(1400, 560, "rgb(255 255 255 / .08)", t))}
        ${phone(shot, 1400, mix(1600, 560, comes), 520, { ry: mix(-40, -11, comes), rx: 4, rz: 1.5, over: icon })}
        ${type(["Now on", "Android."], 130, 200, 200, t - 0.12, { colour: DARK })}
        <div style="position:absolute;left:130px;top:690px;transform-origin:0 50%;transform:scale(${n(max(0, spring((t - 0.6) * 1.7)))})"><span class="chip" style="display:inline-flex;align-items:center;gap:26px;font-size:62px;line-height:1;padding:24px 50px 24px 40px;background:${DARK};color:${CREAM}"><svg viewBox="0 0 24 24" style="width:84px;height:84px;fill:#5fd08a;flex:none"><path d="${ROBOT}"/></svg><span style="padding-top:12px">elefonto.com/get</span></span></div>`;
    },

    today: (now) => {
      const { t, c } = now;
      const day = smooth((t - c.turn) / 0.1) > 0.5 ? 1 : 0;
      const flash = t < c.turn ? 0 : 1 - smooth((t - c.turn) / 0.5);
      const tight = spring((t - c.turn - 0.7) * 1.1);
      const calls = t > c.turn + 0.45;
      return `${camera(`${rooms({ t, day, apart: day ? 1 - smooth((t - c.turn - 0.6) / 0.7) : 1, shut: day ? smooth((t - c.turn - 0.1) / 0.3) : 0, him: { smile: day ? 1 : -0.2, tilt: day ? 0 : 10, arm: calls ? "phone" : undefined }, her: { smile: day ? 1 : -0.2, tilt: day ? 0 : 8, arm: t > c.turn + 0.85 ? "phone" : undefined } })}
        ${svg(`${day ? string(cord([712, 640], [1248, 640], mix(400, 40, clamp(tight, 0, 1.15)), tight > 0.4 ? 0.35 : 0, t), 19, false) : ""}${tight > 0.6 ? hearts(960, 560, t + 2, 7) : ""}`)}`, 960, 640, 1 + 0.06 * smooth(t / c.end))}
        <div class="layer" style="background:#fff3dc;opacity:${n(flash)}"></div>
        ${type(["Don’t wait for tomorrow."], 960, 84, 116, t - c.line, { align: "center", leaves: c.turn - c.line - 0.1 })}
        ${day ? `<div class="paper" style="left:838px;top:90px;width:244px;height:240px;overflow:hidden;text-align:center;transform:scale(${n(max(0, spring((t - c.turn) * 1.8)))}) rotate(-3deg)"><div style="height:62px;background:${GREEN}"></div><p class="big" style="font-size:88px;padding-top:42px">Today</p></div>` : ""}`;
    },

    end: (now) => {
      const { t, c, small } = now;
      const k = 2.75;
      return `${ground("#12402f", "#2a7d5e", 50, 36)}${svg(`${stars(t)}${disc(960, 380, 380, "#23715400", t)}${string(cord([-40, 70], [1960, 70], 130, 0.04, t), 17)}
        ${[["papa", 420, 1], ["nani", 160, 1], ["didi", 1500, -1], ["mammi", 1760, -1]].map(([who, x, faces], i) => { const up = spring((t - 0.25 - i * 0.1) * 1.4); return person(who, x, 1100 + 460 * (1 - up), 1.28, { faces, t, seed: i, arm: "wave" }); }).join("")}
        <g transform="translate(${960 - 197 * k} 440) scale(${k})">${word(k, t, 0.05)}</g>`)}
        ${type("Call the ones you *miss.", 960, 590, 92, t - c.line, { align: "center" })}
        ${t > c.site ? `<div style="position:absolute;left:0;right:0;top:752px;text-align:center;transform:scale(${n(max(0, spring((t - c.site) * 1.8)))})"><span class="chip" style="font-size:58px;line-height:1;padding:26px 52px 16px;background:${AMBER};color:${DARK}">www.elefonto.com</span><p style="font:600 36px/1 var(--font-mukta);color:${CREAM};margin:26px 0 0">On the web and on Android</p></div>` : ""}
        <p style="position:absolute;left:590px;width:740px;bottom:26px;margin:0;text-align:center;text-wrap:balance;font:500 24px/1.3 var(--font-mukta);color:${CREAM};opacity:.8">${small}</p>`;
    },
  };

  /** The string sweeps across, and the next scene follows behind it. `way` is -1 from the left. */
  const sweep = (k, way) => {
    const points = Array.from({ length: 7 }, (_, i) => {
      const x = W + 170 - (W + 340) * smooth(k) + 110 * sin(i * 1.1 + k * 5);
      return [way < 0 ? W - x : x, -60 + i * 200];
    });
    return points.slice(1).reduce((all, [x, y], i) => {
      const [a, b] = points[i];
      return `${all}C${n(a)} ${n((b + y) / 2)} ${n(x)} ${n((b + y) / 2)} ${n(x)} ${n(y)}`;
    }, `M${n(points[0][0])} ${n(points[0][1])}`);
  };

  window.draw = async (now) => {
    const stage = document.querySelector("#stage");
    const whole = (one) => `<div class="layer">${SCENES[one.scene](one)}</div>`;
    if (!now.before) stage.innerHTML = whole(now);
    else if (now.way === "iris") {
      const r = 1250 * smooth(now.sweep) ** 1.3;
      stage.innerHTML = `${whole(now.before)}<div class="layer" style="clip-path:circle(${n(r)}px at 960px 540px)">${whole(now)}</div>${svg(`<circle cx="960" cy="540" r="${n(r)}" fill="none" stroke="${AMBER}" stroke-width="26"/><circle cx="960" cy="540" r="${n(r)}" fill="none" stroke="${RED}" stroke-width="26" stroke-dasharray="22 52"/>`)}`;
    } else {
      const d = sweep(now.sweep, now.way);
      stage.innerHTML = `${whole(now.before)}<div class="layer" style="clip-path:path('${d}H${now.way < 0 ? -400 : W + 400}V-60Z')">${whole(now)}</div>${svg(string(d, 34))}`;
    }
    await Promise.all([...stage.querySelectorAll("img")].map((image) => image.decode()));
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  };
  window.ready = true;
})();
