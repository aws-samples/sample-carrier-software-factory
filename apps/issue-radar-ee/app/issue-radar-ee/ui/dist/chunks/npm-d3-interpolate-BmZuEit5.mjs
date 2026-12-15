import { a as e, i as t, l as n, n as r, o as i, r as a, t as o } from "./npm-d3-CXF-ej7e.mjs";
import { t as s } from "./npm-d3-color-BwHgE-2y.mjs";
//#region node_modules/d3-interpolate/src/numberArray.js
function c(e, t) {
	t ||= [];
	var n = e ? Math.min(t.length, e.length) : 0, r = t.slice(), i;
	return function(a) {
		for (i = 0; i < n; ++i) r[i] = e[i] * (1 - a) + t[i] * a;
		return r;
	};
}
function l(e) {
	return ArrayBuffer.isView(e) && !(e instanceof DataView);
}
//#endregion
//#region node_modules/d3-interpolate/src/array.js
function u(e, t) {
	for (var n = t ? t.length : 0, r = e ? Math.min(n, e.length) : 0, i = Array(r), a = Array(n), o = 0; o < r; ++o) i[o] = p(e[o], t[o]);
	for (; o < n; ++o) a[o] = t[o];
	return function(e) {
		for (o = 0; o < r; ++o) a[o] = i[o](e);
		return a;
	};
}
//#endregion
//#region node_modules/d3-interpolate/src/date.js
function d(e, t) {
	var n = /* @__PURE__ */ new Date();
	return e = +e, t = +t, function(r) {
		return n.setTime(e * (1 - r) + t * r), n;
	};
}
//#endregion
//#region node_modules/d3-interpolate/src/object.js
function f(e, t) {
	var n = {}, r = {}, i;
	for (i in (typeof e != "object" || !e) && (e = {}), (typeof t != "object" || !t) && (t = {}), t) i in e ? n[i] = p(e[i], t[i]) : r[i] = t[i];
	return function(e) {
		for (i in n) r[i] = n[i](e);
		return r;
	};
}
//#endregion
//#region node_modules/d3-interpolate/src/value.js
function p(e, t) {
	var s = typeof t, p;
	return t == null || s === "boolean" ? i(t) : (s === "number" ? r : s === "string" ? (p = n(t)) ? (t = p, a) : o : t instanceof n ? a : t instanceof Date ? d : l(t) ? c : Array.isArray(t) ? u : typeof t.valueOf != "function" && typeof t.toString != "function" || isNaN(t) ? f : r)(e, t);
}
//#endregion
//#region node_modules/d3-interpolate/src/round.js
function m(e, t) {
	return e = +e, t = +t, function(n) {
		return Math.round(e * (1 - n) + t * n);
	};
}
//#endregion
//#region node_modules/d3-interpolate/src/hcl.js
function h(t) {
	return function(n, r) {
		var i = t((n = s(n)).h, (r = s(r)).h), a = e(n.c, r.c), o = e(n.l, r.l), c = e(n.opacity, r.opacity);
		return function(e) {
			return n.h = i(e), n.c = a(e), n.l = o(e), n.opacity = c(e), n + "";
		};
	};
}
var g = h(t);
//#endregion
export { m as n, p as r, g as t };
