import { r as e } from "./rolldown-runtime-BPCzCO3I.mjs";
//#region node_modules/html-to-image/es/util.js
function t(e, t) {
	if (e.match(/^[a-z]+:\/\//i)) return e;
	if (e.match(/^\/\//)) return window.location.protocol + e;
	if (e.match(/^[a-z]+:/i)) return e;
	let n = document.implementation.createHTMLDocument(), r = n.createElement("base"), i = n.createElement("a");
	return n.head.appendChild(r), n.body.appendChild(i), t && (r.href = t), i.href = e, i.href;
}
var n = (() => {
	let e = 0, t = () => `0000${(Math.random() * 36 ** 4 | 0).toString(36)}`.slice(-4);
	return () => (e += 1, `u${t()}${e}`);
})();
function r(e) {
	let t = [];
	for (let n = 0, r = e.length; n < r; n++) t.push(e[n]);
	return t;
}
var i = null;
function a(e = {}) {
	return i || (e.includeStyleProperties ? (i = e.includeStyleProperties, i) : (i = r(window.getComputedStyle(document.documentElement)), i));
}
function o(e, t) {
	let n = (e.ownerDocument.defaultView || window).getComputedStyle(e).getPropertyValue(t);
	return n ? parseFloat(n.replace("px", "")) : 0;
}
function s(e) {
	let t = o(e, "border-left-width"), n = o(e, "border-right-width");
	return e.clientWidth + t + n;
}
function c(e) {
	let t = o(e, "border-top-width"), n = o(e, "border-bottom-width");
	return e.clientHeight + t + n;
}
function l(e, t = {}) {
	return {
		width: t.width || s(e),
		height: t.height || c(e)
	};
}
function ee() {
	let e, t;
	try {
		t = process;
	} catch {}
	let n = t && t.env ? t.env.devicePixelRatio : null;
	return n && (e = parseInt(n, 10), Number.isNaN(e) && (e = 1)), e || window.devicePixelRatio || 1;
}
var u = 16384;
function d(e) {
	(e.width > u || e.height > u) && (e.width > u && e.height > u ? e.width > e.height ? (e.height *= u / e.width, e.width = u) : (e.width *= u / e.height, e.height = u) : e.width > u ? (e.height *= u / e.width, e.width = u) : (e.width *= u / e.height, e.height = u));
}
function te(e, t = {}) {
	return e.toBlob ? new Promise((n) => {
		e.toBlob(n, t.type ? t.type : "image/png", t.quality ? t.quality : 1);
	}) : new Promise((n) => {
		let r = window.atob(e.toDataURL(t.type ? t.type : void 0, t.quality ? t.quality : void 0).split(",")[1]), i = r.length, a = new Uint8Array(i);
		for (let e = 0; e < i; e += 1) a[e] = r.charCodeAt(e);
		n(new Blob([a], { type: t.type ? t.type : "image/png" }));
	});
}
function f(e) {
	return new Promise((t, n) => {
		let r = new Image();
		r.onload = () => {
			r.decode().then(() => {
				requestAnimationFrame(() => t(r));
			});
		}, r.onerror = n, r.crossOrigin = "anonymous", r.decoding = "async", r.src = e;
	});
}
async function ne(e) {
	return Promise.resolve().then(() => new XMLSerializer().serializeToString(e)).then(encodeURIComponent).then((e) => `data:image/svg+xml;charset=utf-8,${e}`);
}
async function p(e, t, n) {
	let r = "http://www.w3.org/2000/svg", i = document.createElementNS(r, "svg"), a = document.createElementNS(r, "foreignObject");
	return i.setAttribute("width", `${t}`), i.setAttribute("height", `${n}`), i.setAttribute("viewBox", `0 0 ${t} ${n}`), a.setAttribute("width", "100%"), a.setAttribute("height", "100%"), a.setAttribute("x", "0"), a.setAttribute("y", "0"), a.setAttribute("externalResourcesRequired", "true"), i.appendChild(a), a.appendChild(e), ne(i);
}
var m = (e, t) => {
	if (e instanceof t) return !0;
	let n = Object.getPrototypeOf(e);
	return n === null ? !1 : n.constructor.name === t.name || m(n, t);
};
//#endregion
//#region node_modules/html-to-image/es/clone-pseudos.js
function re(e) {
	let t = e.getPropertyValue("content");
	return `${e.cssText} content: '${t.replace(/'|"/g, "")}';`;
}
function h(e, t) {
	return a(t).map((t) => `${t}: ${e.getPropertyValue(t)}${e.getPropertyPriority(t) ? " !important" : ""};`).join(" ");
}
function ie(e, t, n, r) {
	let i = `.${e}:${t}`, a = n.cssText ? re(n) : h(n, r);
	return document.createTextNode(`${i}{${a}}`);
}
function g(e, t, r, i) {
	let a = window.getComputedStyle(e, r), o = a.getPropertyValue("content");
	if (o === "" || o === "none") return;
	let s = n();
	try {
		t.className = `${t.className} ${s}`;
	} catch {
		return;
	}
	let c = document.createElement("style");
	c.appendChild(ie(s, r, a, i)), t.appendChild(c);
}
function ae(e, t, n) {
	g(e, t, ":before", n), g(e, t, ":after", n);
}
//#endregion
//#region node_modules/html-to-image/es/mimes.js
var _ = "application/font-woff", v = "image/jpeg", oe = {
	woff: _,
	woff2: _,
	ttf: "application/font-truetype",
	eot: "application/vnd.ms-fontobject",
	png: "image/png",
	jpg: v,
	jpeg: v,
	gif: "image/gif",
	tiff: "image/tiff",
	svg: "image/svg+xml",
	webp: "image/webp"
};
function y(e) {
	let t = /\.([^./]*?)$/g.exec(e);
	return t ? t[1] : "";
}
function b(e) {
	return oe[y(e).toLowerCase()] || "";
}
//#endregion
//#region node_modules/html-to-image/es/dataurl.js
function se(e) {
	return e.split(/,/)[1];
}
function x(e) {
	return e.search(/^(data:)/) !== -1;
}
function S(e, t) {
	return `data:${t};base64,${e}`;
}
async function C(e, t, n) {
	let r = await fetch(e, t);
	if (r.status === 404) throw Error(`Resource "${r.url}" not found`);
	let i = await r.blob();
	return new Promise((e, t) => {
		let a = new FileReader();
		a.onerror = t, a.onloadend = () => {
			try {
				e(n({
					res: r,
					result: a.result
				}));
			} catch (e) {
				t(e);
			}
		}, a.readAsDataURL(i);
	});
}
var w = {};
function ce(e, t, n) {
	let r = e.replace(/\?.*/, "");
	return n && (r = e), /ttf|otf|eot|woff2?/i.test(r) && (r = r.replace(/.*\//, "")), t ? `[${t}]${r}` : r;
}
async function T(e, t, n) {
	let r = ce(e, t, n.includeQueryParams);
	if (w[r] != null) return w[r];
	n.cacheBust && (e += (/\?/.test(e) ? "&" : "?") + (/* @__PURE__ */ new Date()).getTime());
	let i;
	try {
		i = S(await C(e, n.fetchRequestInit, ({ res: e, result: n }) => (t ||= e.headers.get("Content-Type") || "", se(n))), t);
	} catch (t) {
		i = n.imagePlaceholder || "";
		let r = `Failed to fetch resource: ${e}`;
		t && (r = typeof t == "string" ? t : t.message), r && console.warn(r);
	}
	return w[r] = i, i;
}
//#endregion
//#region node_modules/html-to-image/es/clone-node.js
async function le(e) {
	let t = e.toDataURL();
	return t === "data:," ? e.cloneNode(!1) : f(t);
}
async function ue(e, t) {
	if (e.currentSrc) {
		let t = document.createElement("canvas"), n = t.getContext("2d");
		return t.width = e.clientWidth, t.height = e.clientHeight, n?.drawImage(e, 0, 0, t.width, t.height), f(t.toDataURL());
	}
	let n = e.poster;
	return f(await T(n, b(n), t));
}
async function de(e, t) {
	try {
		if (e?.contentDocument?.body) return await F(e.contentDocument.body, t, !0);
	} catch {}
	return e.cloneNode(!1);
}
async function E(e, t) {
	return m(e, HTMLCanvasElement) ? le(e) : m(e, HTMLVideoElement) ? ue(e, t) : m(e, HTMLIFrameElement) ? de(e, t) : e.cloneNode(O(e));
}
var D = (e) => e.tagName != null && e.tagName.toUpperCase() === "SLOT", O = (e) => e.tagName != null && e.tagName.toUpperCase() === "SVG";
async function k(e, t, n) {
	if (O(t)) return t;
	let i = [];
	return i = D(e) && e.assignedNodes ? r(e.assignedNodes()) : m(e, HTMLIFrameElement) && e.contentDocument?.body ? r(e.contentDocument.body.childNodes) : r((e.shadowRoot ?? e).childNodes), i.length === 0 || m(e, HTMLVideoElement) || await i.reduce((e, r) => e.then(() => F(r, n)).then((e) => {
		e && t.appendChild(e);
	}), Promise.resolve()), t;
}
function A(e, t, n) {
	let r = t.style;
	if (!r) return;
	let i = window.getComputedStyle(e);
	i.cssText ? (r.cssText = i.cssText, r.transformOrigin = i.transformOrigin) : a(n).forEach((n) => {
		let a = i.getPropertyValue(n);
		n === "font-size" && a.endsWith("px") && (a = `${Math.floor(parseFloat(a.substring(0, a.length - 2))) - .1}px`), m(e, HTMLIFrameElement) && n === "display" && a === "inline" && (a = "block"), n === "d" && t.getAttribute("d") && (a = `path(${t.getAttribute("d")})`), r.setProperty(n, a, i.getPropertyPriority(n));
	});
}
function j(e, t) {
	m(e, HTMLTextAreaElement) && (t.innerHTML = e.value), m(e, HTMLInputElement) && t.setAttribute("value", e.value);
}
function M(e, t) {
	if (m(e, HTMLSelectElement)) {
		let n = t, r = Array.from(n.children).find((t) => e.value === t.getAttribute("value"));
		r && r.setAttribute("selected", "");
	}
}
function N(e, t, n) {
	return m(t, Element) && (A(e, t, n), ae(e, t, n), j(e, t), M(e, t)), t;
}
async function P(e, t) {
	let n = e.querySelectorAll ? e.querySelectorAll("use") : [];
	if (n.length === 0) return e;
	let r = {};
	for (let i = 0; i < n.length; i++) {
		let a = n[i].getAttribute("xlink:href");
		if (a) {
			let n = e.querySelector(a), i = document.querySelector(a);
			!n && i && !r[a] && (r[a] = await F(i, t, !0));
		}
	}
	let i = Object.values(r);
	if (i.length) {
		let t = "http://www.w3.org/1999/xhtml", n = document.createElementNS(t, "svg");
		n.setAttribute("xmlns", t), n.style.position = "absolute", n.style.width = "0", n.style.height = "0", n.style.overflow = "hidden", n.style.display = "none";
		let r = document.createElementNS(t, "defs");
		n.appendChild(r);
		for (let e = 0; e < i.length; e++) r.appendChild(i[e]);
		e.appendChild(n);
	}
	return e;
}
async function F(e, t, n) {
	return !n && t.filter && !t.filter(e) ? null : Promise.resolve(e).then((e) => E(e, t)).then((n) => k(e, n, t)).then((n) => N(e, n, t)).then((e) => P(e, t));
}
//#endregion
//#region node_modules/html-to-image/es/embed-resources.js
var I = /url\((['"]?)([^'"]+?)\1\)/g, L = /url\([^)]+\)\s*format\((["']?)([^"']+)\1\)/g, R = /src:\s*(?:url\([^)]+\)\s*format\([^)]+\)[,;]\s*)+/g;
function z(e) {
	let t = e.replace(/([.*+?^${}()|\[\]\/\\])/g, "\\$1");
	return RegExp(`(url\\(['"]?)(${t})(['"]?\\))`, "g");
}
function B(e) {
	let t = [];
	return e.replace(I, (e, n, r) => (t.push(r), e)), t.filter((e) => !x(e));
}
async function V(e, n, r, i, a) {
	try {
		let o = r ? t(n, r) : n, s = b(n), c;
		return c = a ? S(await a(o), s) : await T(o, s, i), e.replace(z(n), `$1${c}$3`);
	} catch {}
	return e;
}
function H(e, { preferredFontFormat: t }) {
	return t ? e.replace(R, (e) => {
		for (;;) {
			let [n, , r] = L.exec(e) || [];
			if (!r) return "";
			if (r === t) return `src: ${n};`;
		}
	}) : e;
}
function U(e) {
	return e.search(I) !== -1;
}
async function W(e, t, n) {
	if (!U(e)) return e;
	let r = H(e, n);
	return B(r).reduce((e, r) => e.then((e) => V(e, r, t, n)), Promise.resolve(r));
}
//#endregion
//#region node_modules/html-to-image/es/embed-images.js
async function G(e, t, n) {
	let r = t.style?.getPropertyValue(e);
	if (r) {
		let i = await W(r, null, n);
		return t.style.setProperty(e, i, t.style.getPropertyPriority(e)), !0;
	}
	return !1;
}
async function fe(e, t) {
	await G("background", e, t) || await G("background-image", e, t), await G("mask", e, t) || await G("-webkit-mask", e, t) || await G("mask-image", e, t) || await G("-webkit-mask-image", e, t);
}
async function pe(e, t) {
	let n = m(e, HTMLImageElement);
	if ((!n || x(e.src)) && (!m(e, SVGImageElement) || x(e.href.baseVal))) return;
	let r = n ? e.src : e.href.baseVal, i = await T(r, b(r), t);
	await new Promise((r, a) => {
		e.onload = r, e.onerror = t.onImageErrorHandler ? (...e) => {
			try {
				r(t.onImageErrorHandler(...e));
			} catch (e) {
				a(e);
			}
		} : a;
		let o = e;
		o.decode &&= r, o.loading === "lazy" && (o.loading = "eager"), n ? (e.srcset = "", e.src = i) : e.href.baseVal = i;
	});
}
async function me(e, t) {
	let n = r(e.childNodes).map((e) => K(e, t));
	await Promise.all(n).then(() => e);
}
async function K(e, t) {
	m(e, Element) && (await fe(e, t), await pe(e, t), await me(e, t));
}
//#endregion
//#region node_modules/html-to-image/es/apply-style.js
function he(e, t) {
	let { style: n } = e;
	t.backgroundColor && (n.backgroundColor = t.backgroundColor), t.width && (n.width = `${t.width}px`), t.height && (n.height = `${t.height}px`);
	let r = t.style;
	return r != null && Object.keys(r).forEach((e) => {
		n[e] = r[e];
	}), e;
}
//#endregion
//#region node_modules/html-to-image/es/embed-webfonts.js
var q = {};
async function J(e) {
	let t = q[e];
	return t ?? (t = {
		url: e,
		cssText: await (await fetch(e)).text()
	}, q[e] = t), t;
}
async function Y(e, t) {
	let n = e.cssText, r = /url\(["']?([^"')]+)["']?\)/g, i = (n.match(/url\([^)]+\)/g) || []).map(async (i) => {
		let a = i.replace(r, "$1");
		return a.startsWith("https://") || (a = new URL(a, e.url).href), C(a, t.fetchRequestInit, ({ result: e }) => (n = n.replace(i, `url(${e})`), [i, e]));
	});
	return Promise.all(i).then(() => n);
}
function X(e) {
	if (e == null) return [];
	let t = [], n = e.replace(/(\/\*[\s\S]*?\*\/)/gi, ""), r = /* @__PURE__ */ RegExp("((@.*?keyframes [\\s\\S]*?){([\\s\\S]*?}\\s*?)})", "gi");
	for (;;) {
		let e = r.exec(n);
		if (e === null) break;
		t.push(e[0]);
	}
	n = n.replace(r, "");
	let i = /@import[\s\S]*?url\([^)]*\)[\s\S]*?;/gi, a = /* @__PURE__ */ RegExp("((\\s*?(?:\\/\\*[\\s\\S]*?\\*\\/)?\\s*?@media[\\s\\S]*?){([\\s\\S]*?)}\\s*?})|(([\\s\\S]*?){([\\s\\S]*?)})", "gi");
	for (;;) {
		let e = i.exec(n);
		if (e === null) {
			if (e = a.exec(n), e === null) break;
			i.lastIndex = a.lastIndex;
		} else a.lastIndex = i.lastIndex;
		t.push(e[0]);
	}
	return t;
}
async function ge(e, t) {
	let n = [], i = [];
	return e.forEach((n) => {
		if ("cssRules" in n) try {
			r(n.cssRules || []).forEach((e, r) => {
				if (e.type === CSSRule.IMPORT_RULE) {
					let a = r + 1, o = e.href, s = J(o).then((e) => Y(e, t)).then((e) => X(e).forEach((e) => {
						try {
							n.insertRule(e, e.startsWith("@import") ? a += 1 : n.cssRules.length);
						} catch (t) {
							console.error("Error inserting rule from remote css", {
								rule: e,
								error: t
							});
						}
					})).catch((e) => {
						console.error("Error loading remote css", e.toString());
					});
					i.push(s);
				}
			});
		} catch (r) {
			let a = e.find((e) => e.href == null) || document.styleSheets[0];
			n.href != null && i.push(J(n.href).then((e) => Y(e, t)).then((e) => X(e).forEach((e) => {
				a.insertRule(e, a.cssRules.length);
			})).catch((e) => {
				console.error("Error loading remote stylesheet", e);
			})), console.error("Error inlining remote css file", r);
		}
	}), Promise.all(i).then(() => (e.forEach((e) => {
		if ("cssRules" in e) try {
			r(e.cssRules || []).forEach((e) => {
				n.push(e);
			});
		} catch (t) {
			console.error(`Error while reading CSS rules from ${e.href}`, t);
		}
	}), n));
}
function _e(e) {
	return e.filter((e) => e.type === CSSRule.FONT_FACE_RULE).filter((e) => U(e.style.getPropertyValue("src")));
}
async function ve(e, t) {
	if (e.ownerDocument == null) throw Error("Provided element is not within a Document");
	return _e(await ge(r(e.ownerDocument.styleSheets), t));
}
function Z(e) {
	return e.trim().replace(/["']/g, "");
}
function ye(e) {
	let t = /* @__PURE__ */ new Set();
	function n(e) {
		(e.style.fontFamily || getComputedStyle(e).fontFamily).split(",").forEach((e) => {
			t.add(Z(e));
		}), Array.from(e.children).forEach((e) => {
			e instanceof HTMLElement && n(e);
		});
	}
	return n(e), t;
}
async function be(e, t) {
	let n = await ve(e, t), r = ye(e);
	return (await Promise.all(n.filter((e) => r.has(Z(e.style.fontFamily))).map((e) => {
		let n = e.parentStyleSheet ? e.parentStyleSheet.href : null;
		return W(e.cssText, n, t);
	}))).join("\n");
}
async function xe(e, t) {
	let n = t.fontEmbedCSS == null ? t.skipFonts ? null : await be(e, t) : t.fontEmbedCSS;
	if (n) {
		let t = document.createElement("style"), r = document.createTextNode(n);
		t.appendChild(r), e.firstChild ? e.insertBefore(t, e.firstChild) : e.appendChild(t);
	}
}
//#endregion
//#region node_modules/html-to-image/es/index.js
var Se = /* @__PURE__ */ e({
	toBlob: () => Ce,
	toCanvas: () => $,
	toSvg: () => Q
});
async function Q(e, t = {}) {
	let { width: n, height: r } = l(e, t), i = await F(e, t, !0);
	return await xe(i, t), await K(i, t), he(i, t), await p(i, n, r);
}
async function $(e, t = {}) {
	let { width: n, height: r } = l(e, t), i = await f(await Q(e, t)), a = document.createElement("canvas"), o = a.getContext("2d"), s = t.pixelRatio || ee(), c = t.canvasWidth || n, u = t.canvasHeight || r;
	return a.width = c * s, a.height = u * s, t.skipAutoScale || d(a), a.style.width = `${c}`, a.style.height = `${u}`, t.backgroundColor && (o.fillStyle = t.backgroundColor, o.fillRect(0, 0, a.width, a.height)), o.drawImage(i, 0, 0, a.width, a.height), a;
}
async function Ce(e, t = {}) {
	return await te(await $(e, t));
}
//#endregion
export { Se as t };
