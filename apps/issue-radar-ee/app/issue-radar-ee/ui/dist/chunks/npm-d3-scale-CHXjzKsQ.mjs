import { a as e, c as t, i as n, o as r, s as i, t as a } from "./npm-d3-array-B4E3_uwf.mjs";
import { n as o } from "./npm-d3-CXF-ej7e.mjs";
import { n as s, r as c } from "./npm-d3-interpolate-BmZuEit5.mjs";
import { a as l, i as u, n as d, o as f, r as p, t as m } from "./npm-d3-format-BYyvqcDQ.mjs";
//#region node_modules/internmap/src/index.js
var h = class extends Map {
	constructor(e, t = _) {
		if (super(), Object.defineProperties(this, {
			_intern: { value: /* @__PURE__ */ new Map() },
			_key: { value: t }
		}), e != null) for (let [t, n] of e) this.set(t, n);
	}
	get(e) {
		return super.get(g(this, e));
	}
	has(e) {
		return super.has(g(this, e));
	}
	set(e, t) {
		return super.set(ee(this, e), t);
	}
	delete(e) {
		return super.delete(te(this, e));
	}
};
function g({ _intern: e, _key: t }, n) {
	let r = t(n);
	return e.has(r) ? e.get(r) : n;
}
function ee({ _intern: e, _key: t }, n) {
	let r = t(n);
	return e.has(r) ? e.get(r) : (e.set(r, n), n);
}
function te({ _intern: e, _key: t }, n) {
	let r = t(n);
	return e.has(r) && (n = e.get(r), e.delete(r)), n;
}
function _(e) {
	return typeof e == "object" && e ? e.valueOf() : e;
}
//#endregion
//#region node_modules/d3-scale/src/init.js
function v(e, t) {
	switch (arguments.length) {
		case 0: break;
		case 1:
			this.range(e);
			break;
		default: this.range(t).domain(e);
	}
	return this;
}
//#endregion
//#region node_modules/d3-scale/src/ordinal.js
var y = Symbol("implicit");
function b() {
	var e = new h(), t = [], n = [], r = y;
	function i(i) {
		let a = e.get(i);
		if (a === void 0) {
			if (r !== y) return r;
			e.set(i, a = t.push(i) - 1);
		}
		return n[a % n.length];
	}
	return i.domain = function(n) {
		if (!arguments.length) return t.slice();
		t = [], e = new h();
		for (let r of n) e.has(r) || e.set(r, t.push(r) - 1);
		return i;
	}, i.range = function(e) {
		return arguments.length ? (n = Array.from(e), i) : n.slice();
	}, i.unknown = function(e) {
		return arguments.length ? (r = e, i) : r;
	}, i.copy = function() {
		return b(t, n).unknown(r);
	}, v.apply(i, arguments), i;
}
//#endregion
//#region node_modules/d3-scale/src/band.js
function x() {
	var e = b().unknown(void 0), t = e.domain, n = e.range, r = 0, i = 1, o, s, c = !1, l = 0, u = 0, d = .5;
	delete e.unknown;
	function f() {
		var e = t().length, f = i < r, p = f ? i : r, m = f ? r : i;
		o = (m - p) / Math.max(1, e - l + u * 2), c && (o = Math.floor(o)), p += (m - p - o * (e - l)) * d, s = o * (1 - l), c && (p = Math.round(p), s = Math.round(s));
		var h = a(e).map(function(e) {
			return p + o * e;
		});
		return n(f ? h.reverse() : h);
	}
	return e.domain = function(e) {
		return arguments.length ? (t(e), f()) : t();
	}, e.range = function(e) {
		return arguments.length ? ([r, i] = e, r = +r, i = +i, f()) : [r, i];
	}, e.rangeRound = function(e) {
		return [r, i] = e, r = +r, i = +i, c = !0, f();
	}, e.bandwidth = function() {
		return s;
	}, e.step = function() {
		return o;
	}, e.round = function(e) {
		return arguments.length ? (c = !!e, f()) : c;
	}, e.padding = function(e) {
		return arguments.length ? (l = Math.min(1, u = +e), f()) : l;
	}, e.paddingInner = function(e) {
		return arguments.length ? (l = Math.min(1, e), f()) : l;
	}, e.paddingOuter = function(e) {
		return arguments.length ? (u = +e, f()) : u;
	}, e.align = function(e) {
		return arguments.length ? (d = Math.max(0, Math.min(1, e)), f()) : d;
	}, e.copy = function() {
		return x(t(), [r, i]).round(c).paddingInner(l).paddingOuter(u).align(d);
	}, v.apply(f(), arguments);
}
//#endregion
//#region node_modules/d3-scale/src/constant.js
function S(e) {
	return function() {
		return e;
	};
}
//#endregion
//#region node_modules/d3-scale/src/number.js
function ne(e) {
	return +e;
}
//#endregion
//#region node_modules/d3-scale/src/continuous.js
var re = [0, 1];
function C(e) {
	return e;
}
function w(e, t) {
	return (t -= e = +e) ? function(n) {
		return (n - e) / t;
	} : S(isNaN(t) ? NaN : .5);
}
function ie(e, t) {
	var n;
	return e > t && (n = e, e = t, t = n), function(n) {
		return Math.max(e, Math.min(t, n));
	};
}
function ae(e, t, n) {
	var r = e[0], i = e[1], a = t[0], o = t[1];
	return i < r ? (r = w(i, r), a = n(o, a)) : (r = w(r, i), a = n(a, o)), function(e) {
		return a(r(e));
	};
}
function oe(e, t, n) {
	var r = Math.min(e.length, t.length) - 1, a = Array(r), o = Array(r), s = -1;
	for (e[r] < e[0] && (e = e.slice().reverse(), t = t.slice().reverse()); ++s < r;) a[s] = w(e[s], e[s + 1]), o[s] = n(t[s], t[s + 1]);
	return function(t) {
		var n = i(e, t, 1, r) - 1;
		return o[n](a[n](t));
	};
}
function se(e, t) {
	return t.domain(e.domain()).range(e.range()).interpolate(e.interpolate()).clamp(e.clamp()).unknown(e.unknown());
}
function ce() {
	var e = re, t = re, n = c, r, i, a, l = C, u, d, f;
	function p() {
		var n = Math.min(e.length, t.length);
		return l !== C && (l = ie(e[0], e[n - 1])), u = n > 2 ? oe : ae, d = f = null, m;
	}
	function m(i) {
		return i == null || isNaN(i = +i) ? a : (d ||= u(e.map(r), t, n))(r(l(i)));
	}
	return m.invert = function(n) {
		return l(i((f ||= u(t, e.map(r), o))(n)));
	}, m.domain = function(t) {
		return arguments.length ? (e = Array.from(t, ne), p()) : e.slice();
	}, m.range = function(e) {
		return arguments.length ? (t = Array.from(e), p()) : t.slice();
	}, m.rangeRound = function(e) {
		return t = Array.from(e), n = s, p();
	}, m.clamp = function(e) {
		return arguments.length ? (l = e ? !0 : C, p()) : l !== C;
	}, m.interpolate = function(e) {
		return arguments.length ? (n = e, p()) : n;
	}, m.unknown = function(e) {
		return arguments.length ? (a = e, m) : a;
	}, function(e, t) {
		return r = e, i = t, p();
	};
}
function le() {
	return ce()(C, C);
}
//#endregion
//#region node_modules/d3-scale/src/tickFormat.js
function ue(t, n, r, i) {
	var a = e(t, n, r), o;
	switch (i = f(i ?? ",f"), i.type) {
		case "s":
			var s = Math.max(Math.abs(t), Math.abs(n));
			return i.precision == null && !isNaN(o = d(a, s)) && (i.precision = o), l(i, s);
		case "":
		case "e":
		case "g":
		case "p":
		case "r":
			i.precision == null && !isNaN(o = m(a, Math.max(Math.abs(t), Math.abs(n)))) && (i.precision = o - (i.type === "e"));
			break;
		case "f":
		case "%": i.precision == null && !isNaN(o = p(a)) && (i.precision = o - (i.type === "%") * 2);
	}
	return u(i);
}
//#endregion
//#region node_modules/d3-scale/src/linear.js
function de(e) {
	var t = e.domain;
	return e.ticks = function(e) {
		var n = t();
		return r(n[0], n[n.length - 1], e ?? 10);
	}, e.tickFormat = function(e, n) {
		var r = t();
		return ue(r[0], r[r.length - 1], e ?? 10, n);
	}, e.nice = function(r) {
		r ??= 10;
		var i = t(), a = 0, o = i.length - 1, s = i[a], c = i[o], l, u, d = 10;
		for (c < s && (u = s, s = c, c = u, u = a, a = o, o = u); d-- > 0;) {
			if (u = n(s, c, r), u === l) return i[a] = s, i[o] = c, t(i);
			if (u > 0) s = Math.floor(s / u) * u, c = Math.ceil(c / u) * u;
			else if (u < 0) s = Math.ceil(s * u) / u, c = Math.floor(c * u) / u;
			else break;
			l = u;
		}
		return e;
	}, e;
}
function fe() {
	var e = le();
	return e.copy = function() {
		return se(e, fe());
	}, v.apply(e, arguments), de(e);
}
//#endregion
//#region node_modules/d3-scale/src/nice.js
function pe(e, t) {
	e = e.slice();
	var n = 0, r = e.length - 1, i = e[n], a = e[r], o;
	return a < i && (o = n, n = r, r = o, o = i, i = a, a = o), e[n] = t.floor(i), e[r] = t.ceil(a), e;
}
//#endregion
//#region node_modules/d3-time/src/interval.js
var T = /* @__PURE__ */ new Date(), E = /* @__PURE__ */ new Date();
function D(e, t, n, r) {
	function i(t) {
		return e(t = arguments.length === 0 ? /* @__PURE__ */ new Date() : /* @__PURE__ */ new Date(+t)), t;
	}
	return i.floor = (t) => (e(t = /* @__PURE__ */ new Date(+t)), t), i.ceil = (n) => (e(n = /* @__PURE__ */ new Date(n - 1)), t(n, 1), e(n), n), i.round = (e) => {
		let t = i(e), n = i.ceil(e);
		return e - t < n - e ? t : n;
	}, i.offset = (e, n) => (t(e = /* @__PURE__ */ new Date(+e), n == null ? 1 : Math.floor(n)), e), i.range = (n, r, a) => {
		let o = [];
		if (n = i.ceil(n), a = a == null ? 1 : Math.floor(a), !(n < r) || !(a > 0)) return o;
		let s;
		do
			o.push(s = /* @__PURE__ */ new Date(+n)), t(n, a), e(n);
		while (s < n && n < r);
		return o;
	}, i.filter = (n) => D((t) => {
		if (t >= t) for (; e(t), !n(t);) t.setTime(t - 1);
	}, (e, r) => {
		if (e >= e) {
			if (r < 0) for (; ++r <= 0;) for (; t(e, -1), !n(e););
			else for (; --r >= 0;) for (; t(e, 1), !n(e););
		}
	}), n && (i.count = (t, r) => (T.setTime(+t), E.setTime(+r), e(T), e(E), Math.floor(n(T, E))), i.every = (e) => (e = Math.floor(e), !isFinite(e) || !(e > 0) ? null : e > 1 ? i.filter(r ? (t) => r(t) % e === 0 : (t) => i.count(0, t) % e === 0) : i)), i;
}
//#endregion
//#region node_modules/d3-time/src/millisecond.js
var O = D(() => {}, (e, t) => {
	e.setTime(+e + t);
}, (e, t) => t - e);
O.every = (e) => (e = Math.floor(e), !isFinite(e) || !(e > 0) ? null : e > 1 ? D((t) => {
	t.setTime(Math.floor(t / e) * e);
}, (t, n) => {
	t.setTime(+t + n * e);
}, (t, n) => (n - t) / e) : O), O.range;
//#endregion
//#region node_modules/d3-time/src/duration.js
var k = 1e3, A = k * 60, j = A * 60, M = j * 24, me = M * 7, he = M * 30, ge = M * 365, N = D((e) => {
	e.setTime(e - e.getMilliseconds());
}, (e, t) => {
	e.setTime(+e + t * k);
}, (e, t) => (t - e) / k, (e) => e.getUTCSeconds());
N.range;
//#endregion
//#region node_modules/d3-time/src/minute.js
var P = D((e) => {
	e.setTime(e - e.getMilliseconds() - e.getSeconds() * k);
}, (e, t) => {
	e.setTime(+e + t * A);
}, (e, t) => (t - e) / A, (e) => e.getMinutes());
P.range;
var _e = D((e) => {
	e.setUTCSeconds(0, 0);
}, (e, t) => {
	e.setTime(+e + t * A);
}, (e, t) => (t - e) / A, (e) => e.getUTCMinutes());
_e.range;
//#endregion
//#region node_modules/d3-time/src/hour.js
var F = D((e) => {
	e.setTime(e - e.getMilliseconds() - e.getSeconds() * k - e.getMinutes() * A);
}, (e, t) => {
	e.setTime(+e + t * j);
}, (e, t) => (t - e) / j, (e) => e.getHours());
F.range;
var ve = D((e) => {
	e.setUTCMinutes(0, 0, 0);
}, (e, t) => {
	e.setTime(+e + t * j);
}, (e, t) => (t - e) / j, (e) => e.getUTCHours());
ve.range;
//#endregion
//#region node_modules/d3-time/src/day.js
var I = D((e) => e.setHours(0, 0, 0, 0), (e, t) => e.setDate(e.getDate() + t), (e, t) => (t - e - (t.getTimezoneOffset() - e.getTimezoneOffset()) * A) / M, (e) => e.getDate() - 1);
I.range;
var ye = D((e) => {
	e.setUTCHours(0, 0, 0, 0);
}, (e, t) => {
	e.setUTCDate(e.getUTCDate() + t);
}, (e, t) => (t - e) / M, (e) => e.getUTCDate() - 1);
ye.range;
var be = D((e) => {
	e.setUTCHours(0, 0, 0, 0);
}, (e, t) => {
	e.setUTCDate(e.getUTCDate() + t);
}, (e, t) => (t - e) / M, (e) => Math.floor(e / M));
be.range;
//#endregion
//#region node_modules/d3-time/src/week.js
function L(e) {
	return D((t) => {
		t.setDate(t.getDate() - (t.getDay() + 7 - e) % 7), t.setHours(0, 0, 0, 0);
	}, (e, t) => {
		e.setDate(e.getDate() + t * 7);
	}, (e, t) => (t - e - (t.getTimezoneOffset() - e.getTimezoneOffset()) * A) / me);
}
var R = L(0), z = L(1), xe = L(2), Se = L(3), B = L(4), Ce = L(5), we = L(6);
R.range, z.range, xe.range, Se.range, B.range, Ce.range, we.range;
function V(e) {
	return D((t) => {
		t.setUTCDate(t.getUTCDate() - (t.getUTCDay() + 7 - e) % 7), t.setUTCHours(0, 0, 0, 0);
	}, (e, t) => {
		e.setUTCDate(e.getUTCDate() + t * 7);
	}, (e, t) => (t - e) / me);
}
var H = V(0), U = V(1), Te = V(2), Ee = V(3), W = V(4), De = V(5), Oe = V(6);
H.range, U.range, Te.range, Ee.range, W.range, De.range, Oe.range;
//#endregion
//#region node_modules/d3-time/src/month.js
var G = D((e) => {
	e.setDate(1), e.setHours(0, 0, 0, 0);
}, (e, t) => {
	e.setMonth(e.getMonth() + t);
}, (e, t) => t.getMonth() - e.getMonth() + (t.getFullYear() - e.getFullYear()) * 12, (e) => e.getMonth());
G.range;
var ke = D((e) => {
	e.setUTCDate(1), e.setUTCHours(0, 0, 0, 0);
}, (e, t) => {
	e.setUTCMonth(e.getUTCMonth() + t);
}, (e, t) => t.getUTCMonth() - e.getUTCMonth() + (t.getUTCFullYear() - e.getUTCFullYear()) * 12, (e) => e.getUTCMonth());
ke.range;
//#endregion
//#region node_modules/d3-time/src/year.js
var K = D((e) => {
	e.setMonth(0, 1), e.setHours(0, 0, 0, 0);
}, (e, t) => {
	e.setFullYear(e.getFullYear() + t);
}, (e, t) => t.getFullYear() - e.getFullYear(), (e) => e.getFullYear());
K.every = (e) => !isFinite(e = Math.floor(e)) || !(e > 0) ? null : D((t) => {
	t.setFullYear(Math.floor(t.getFullYear() / e) * e), t.setMonth(0, 1), t.setHours(0, 0, 0, 0);
}, (t, n) => {
	t.setFullYear(t.getFullYear() + n * e);
}), K.range;
var q = D((e) => {
	e.setUTCMonth(0, 1), e.setUTCHours(0, 0, 0, 0);
}, (e, t) => {
	e.setUTCFullYear(e.getUTCFullYear() + t);
}, (e, t) => t.getUTCFullYear() - e.getUTCFullYear(), (e) => e.getUTCFullYear());
q.every = (e) => !isFinite(e = Math.floor(e)) || !(e > 0) ? null : D((t) => {
	t.setUTCFullYear(Math.floor(t.getUTCFullYear() / e) * e), t.setUTCMonth(0, 1), t.setUTCHours(0, 0, 0, 0);
}, (t, n) => {
	t.setUTCFullYear(t.getUTCFullYear() + n * e);
}), q.range;
//#endregion
//#region node_modules/d3-time/src/ticks.js
function Ae(n, r, i, a, o, s) {
	let c = [
		[
			N,
			1,
			k
		],
		[
			N,
			5,
			5 * k
		],
		[
			N,
			15,
			15 * k
		],
		[
			N,
			30,
			30 * k
		],
		[
			s,
			1,
			A
		],
		[
			s,
			5,
			5 * A
		],
		[
			s,
			15,
			15 * A
		],
		[
			s,
			30,
			30 * A
		],
		[
			o,
			1,
			j
		],
		[
			o,
			3,
			3 * j
		],
		[
			o,
			6,
			6 * j
		],
		[
			o,
			12,
			12 * j
		],
		[
			a,
			1,
			M
		],
		[
			a,
			2,
			2 * M
		],
		[
			i,
			1,
			me
		],
		[
			r,
			1,
			he
		],
		[
			r,
			3,
			3 * he
		],
		[
			n,
			1,
			ge
		]
	];
	function l(e, t, n) {
		let r = t < e;
		r && ([e, t] = [t, e]);
		let i = n && typeof n.range == "function" ? n : u(e, t, n), a = i ? i.range(e, +t + 1) : [];
		return r ? a.reverse() : a;
	}
	function u(r, i, a) {
		let o = Math.abs(i - r) / a, s = t(([, , e]) => e).right(c, o);
		if (s === c.length) return n.every(e(r / ge, i / ge, a));
		if (s === 0) return O.every(Math.max(e(r, i, a), 1));
		let [l, u] = c[o / c[s - 1][2] < c[s][2] / o ? s - 1 : s];
		return l.every(u);
	}
	return [l, u];
}
var [je, Me] = Ae(q, ke, H, be, ve, _e), [Ne, Pe] = Ae(K, G, R, I, F, P);
//#endregion
//#region node_modules/d3-time-format/src/locale.js
function Fe(e) {
	if (0 <= e.y && e.y < 100) {
		var t = new Date(-1, e.m, e.d, e.H, e.M, e.S, e.L);
		return t.setFullYear(e.y), t;
	}
	return new Date(e.y, e.m, e.d, e.H, e.M, e.S, e.L);
}
function Ie(e) {
	if (0 <= e.y && e.y < 100) {
		var t = new Date(Date.UTC(-1, e.m, e.d, e.H, e.M, e.S, e.L));
		return t.setUTCFullYear(e.y), t;
	}
	return new Date(Date.UTC(e.y, e.m, e.d, e.H, e.M, e.S, e.L));
}
function J(e, t, n) {
	return {
		y: e,
		m: t,
		d: n,
		H: 0,
		M: 0,
		S: 0,
		L: 0
	};
}
function Le(e) {
	var t = e.dateTime, n = e.date, r = e.time, i = e.periods, a = e.days, o = e.shortDays, s = e.months, c = e.shortMonths, l = Z(i), u = Q(i), d = Z(a), f = Q(a), p = Z(o), m = Q(o), h = Z(s), g = Q(s), ee = Z(c), te = Q(c), _ = {
		a: ce,
		A: le,
		b: ue,
		B: de,
		c: null,
		d: ct,
		e: ct,
		f: pt,
		g: wt,
		G: Et,
		H: lt,
		I: ut,
		j: dt,
		L: ft,
		m: mt,
		M: ht,
		p: fe,
		q: pe,
		Q: Yt,
		s: Xt,
		S: gt,
		u: _t,
		U: vt,
		V: bt,
		w: xt,
		W: St,
		x: null,
		X: null,
		y: Ct,
		Y: Tt,
		Z: Dt,
		"%": Jt
	}, v = {
		a: T,
		A: E,
		b: D,
		B: O,
		c: null,
		d: Ot,
		e: Ot,
		f: Nt,
		g: Wt,
		G: Kt,
		H: kt,
		I: At,
		j: jt,
		L: Mt,
		m: Pt,
		M: Ft,
		p: k,
		q: A,
		Q: Yt,
		s: Xt,
		S: It,
		u: Lt,
		U: Rt,
		V: Bt,
		w: Vt,
		W: Ht,
		x: null,
		X: null,
		y: Ut,
		Y: Gt,
		Z: qt,
		"%": Jt
	}, y = {
		a: re,
		A: C,
		b: w,
		B: ie,
		c: ae,
		d: Qe,
		e: Qe,
		f: it,
		g: Je,
		G: qe,
		H: et,
		I: et,
		j: $e,
		L: rt,
		m: Ze,
		M: tt,
		p: ne,
		q: Xe,
		Q: ot,
		s: st,
		S: nt,
		u: Ue,
		U: We,
		V: Ge,
		w: He,
		W: Ke,
		x: oe,
		X: se,
		y: Je,
		Y: qe,
		Z: Ye,
		"%": at
	};
	_.x = b(n, _), _.X = b(r, _), _.c = b(t, _), v.x = b(n, v), v.X = b(r, v), v.c = b(t, v);
	function b(e, t) {
		return function(n) {
			var r = [], i = -1, a = 0, o = e.length, s, c, l;
			for (n instanceof Date || (n = /* @__PURE__ */ new Date(+n)); ++i < o;) e.charCodeAt(i) === 37 && (r.push(e.slice(a, i)), (c = Re[s = e.charAt(++i)]) == null ? c = s === "e" ? " " : "0" : s = e.charAt(++i), (l = t[s]) && (s = l(n, c)), r.push(s), a = i + 1);
			return r.push(e.slice(a, i)), r.join("");
		};
	}
	function x(e, t) {
		return function(n) {
			var r = J(1900, void 0, 1), i = S(r, e, n += "", 0), a, o;
			if (i != n.length) return null;
			if ("Q" in r) return new Date(r.Q);
			if ("s" in r) return new Date(r.s * 1e3 + ("L" in r ? r.L : 0));
			if (t && !("Z" in r) && (r.Z = 0), "p" in r && (r.H = r.H % 12 + r.p * 12), r.m === void 0 && (r.m = "q" in r ? r.q : 0), "V" in r) {
				if (r.V < 1 || r.V > 53) return null;
				"w" in r || (r.w = 1), "Z" in r ? (a = Ie(J(r.y, 0, 1)), o = a.getUTCDay(), a = o > 4 || o === 0 ? U.ceil(a) : U(a), a = ye.offset(a, (r.V - 1) * 7), r.y = a.getUTCFullYear(), r.m = a.getUTCMonth(), r.d = a.getUTCDate() + (r.w + 6) % 7) : (a = Fe(J(r.y, 0, 1)), o = a.getDay(), a = o > 4 || o === 0 ? z.ceil(a) : z(a), a = I.offset(a, (r.V - 1) * 7), r.y = a.getFullYear(), r.m = a.getMonth(), r.d = a.getDate() + (r.w + 6) % 7);
			} else ("W" in r || "U" in r) && ("w" in r || (r.w = "u" in r ? r.u % 7 : +("W" in r)), o = "Z" in r ? Ie(J(r.y, 0, 1)).getUTCDay() : Fe(J(r.y, 0, 1)).getDay(), r.m = 0, r.d = "W" in r ? (r.w + 6) % 7 + r.W * 7 - (o + 5) % 7 : r.w + r.U * 7 - (o + 6) % 7);
			return "Z" in r ? (r.H += r.Z / 100 | 0, r.M += r.Z % 100, Ie(r)) : Fe(r);
		};
	}
	function S(e, t, n, r) {
		for (var i = 0, a = t.length, o = n.length, s, c; i < a;) {
			if (r >= o) return -1;
			if (s = t.charCodeAt(i++), s === 37) {
				if (s = t.charAt(i++), c = y[s in Re ? t.charAt(i++) : s], !c || (r = c(e, n, r)) < 0) return -1;
			} else if (s != n.charCodeAt(r++)) return -1;
		}
		return r;
	}
	function ne(e, t, n) {
		var r = l.exec(t.slice(n));
		return r ? (e.p = u.get(r[0].toLowerCase()), n + r[0].length) : -1;
	}
	function re(e, t, n) {
		var r = p.exec(t.slice(n));
		return r ? (e.w = m.get(r[0].toLowerCase()), n + r[0].length) : -1;
	}
	function C(e, t, n) {
		var r = d.exec(t.slice(n));
		return r ? (e.w = f.get(r[0].toLowerCase()), n + r[0].length) : -1;
	}
	function w(e, t, n) {
		var r = ee.exec(t.slice(n));
		return r ? (e.m = te.get(r[0].toLowerCase()), n + r[0].length) : -1;
	}
	function ie(e, t, n) {
		var r = h.exec(t.slice(n));
		return r ? (e.m = g.get(r[0].toLowerCase()), n + r[0].length) : -1;
	}
	function ae(e, n, r) {
		return S(e, t, n, r);
	}
	function oe(e, t, r) {
		return S(e, n, t, r);
	}
	function se(e, t, n) {
		return S(e, r, t, n);
	}
	function ce(e) {
		return o[e.getDay()];
	}
	function le(e) {
		return a[e.getDay()];
	}
	function ue(e) {
		return c[e.getMonth()];
	}
	function de(e) {
		return s[e.getMonth()];
	}
	function fe(e) {
		return i[+(e.getHours() >= 12)];
	}
	function pe(e) {
		return 1 + ~~(e.getMonth() / 3);
	}
	function T(e) {
		return o[e.getUTCDay()];
	}
	function E(e) {
		return a[e.getUTCDay()];
	}
	function D(e) {
		return c[e.getUTCMonth()];
	}
	function O(e) {
		return s[e.getUTCMonth()];
	}
	function k(e) {
		return i[+(e.getUTCHours() >= 12)];
	}
	function A(e) {
		return 1 + ~~(e.getUTCMonth() / 3);
	}
	return {
		format: function(e) {
			var t = b(e += "", _);
			return t.toString = function() {
				return e;
			}, t;
		},
		parse: function(e) {
			var t = x(e += "", !1);
			return t.toString = function() {
				return e;
			}, t;
		},
		utcFormat: function(e) {
			var t = b(e += "", v);
			return t.toString = function() {
				return e;
			}, t;
		},
		utcParse: function(e) {
			var t = x(e += "", !0);
			return t.toString = function() {
				return e;
			}, t;
		}
	};
}
var Re = {
	"-": "",
	_: " ",
	0: "0"
}, Y = /^\s*\d+/, ze = /^%/, Be = /[\\^$*+?|[\]().{}]/g;
function X(e, t, n) {
	var r = e < 0 ? "-" : "", i = (r ? -e : e) + "", a = i.length;
	return r + (a < n ? Array(n - a + 1).join(t) + i : i);
}
function Ve(e) {
	return e.replace(Be, "\\$&");
}
function Z(e) {
	return RegExp("^(?:" + e.map(Ve).join("|") + ")", "i");
}
function Q(e) {
	return new Map(e.map((e, t) => [e.toLowerCase(), t]));
}
function He(e, t, n) {
	var r = Y.exec(t.slice(n, n + 1));
	return r ? (e.w = +r[0], n + r[0].length) : -1;
}
function Ue(e, t, n) {
	var r = Y.exec(t.slice(n, n + 1));
	return r ? (e.u = +r[0], n + r[0].length) : -1;
}
function We(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.U = +r[0], n + r[0].length) : -1;
}
function Ge(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.V = +r[0], n + r[0].length) : -1;
}
function Ke(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.W = +r[0], n + r[0].length) : -1;
}
function qe(e, t, n) {
	var r = Y.exec(t.slice(n, n + 4));
	return r ? (e.y = +r[0], n + r[0].length) : -1;
}
function Je(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.y = +r[0] + (+r[0] > 68 ? 1900 : 2e3), n + r[0].length) : -1;
}
function Ye(e, t, n) {
	var r = /^(Z)|([+-]\d\d)(?::?(\d\d))?/.exec(t.slice(n, n + 6));
	return r ? (e.Z = r[1] ? 0 : -(r[2] + (r[3] || "00")), n + r[0].length) : -1;
}
function Xe(e, t, n) {
	var r = Y.exec(t.slice(n, n + 1));
	return r ? (e.q = r[0] * 3 - 3, n + r[0].length) : -1;
}
function Ze(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.m = r[0] - 1, n + r[0].length) : -1;
}
function Qe(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.d = +r[0], n + r[0].length) : -1;
}
function $e(e, t, n) {
	var r = Y.exec(t.slice(n, n + 3));
	return r ? (e.m = 0, e.d = +r[0], n + r[0].length) : -1;
}
function et(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.H = +r[0], n + r[0].length) : -1;
}
function tt(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.M = +r[0], n + r[0].length) : -1;
}
function nt(e, t, n) {
	var r = Y.exec(t.slice(n, n + 2));
	return r ? (e.S = +r[0], n + r[0].length) : -1;
}
function rt(e, t, n) {
	var r = Y.exec(t.slice(n, n + 3));
	return r ? (e.L = +r[0], n + r[0].length) : -1;
}
function it(e, t, n) {
	var r = Y.exec(t.slice(n, n + 6));
	return r ? (e.L = Math.floor(r[0] / 1e3), n + r[0].length) : -1;
}
function at(e, t, n) {
	var r = ze.exec(t.slice(n, n + 1));
	return r ? n + r[0].length : -1;
}
function ot(e, t, n) {
	var r = Y.exec(t.slice(n));
	return r ? (e.Q = +r[0], n + r[0].length) : -1;
}
function st(e, t, n) {
	var r = Y.exec(t.slice(n));
	return r ? (e.s = +r[0], n + r[0].length) : -1;
}
function ct(e, t) {
	return X(e.getDate(), t, 2);
}
function lt(e, t) {
	return X(e.getHours(), t, 2);
}
function ut(e, t) {
	return X(e.getHours() % 12 || 12, t, 2);
}
function dt(e, t) {
	return X(1 + I.count(K(e), e), t, 3);
}
function ft(e, t) {
	return X(e.getMilliseconds(), t, 3);
}
function pt(e, t) {
	return ft(e, t) + "000";
}
function mt(e, t) {
	return X(e.getMonth() + 1, t, 2);
}
function ht(e, t) {
	return X(e.getMinutes(), t, 2);
}
function gt(e, t) {
	return X(e.getSeconds(), t, 2);
}
function _t(e) {
	var t = e.getDay();
	return t === 0 ? 7 : t;
}
function vt(e, t) {
	return X(R.count(K(e) - 1, e), t, 2);
}
function yt(e) {
	var t = e.getDay();
	return t >= 4 || t === 0 ? B(e) : B.ceil(e);
}
function bt(e, t) {
	return e = yt(e), X(B.count(K(e), e) + (K(e).getDay() === 4), t, 2);
}
function xt(e) {
	return e.getDay();
}
function St(e, t) {
	return X(z.count(K(e) - 1, e), t, 2);
}
function Ct(e, t) {
	return X(e.getFullYear() % 100, t, 2);
}
function wt(e, t) {
	return e = yt(e), X(e.getFullYear() % 100, t, 2);
}
function Tt(e, t) {
	return X(e.getFullYear() % 1e4, t, 4);
}
function Et(e, t) {
	var n = e.getDay();
	return e = n >= 4 || n === 0 ? B(e) : B.ceil(e), X(e.getFullYear() % 1e4, t, 4);
}
function Dt(e) {
	var t = e.getTimezoneOffset();
	return (t > 0 ? "-" : (t *= -1, "+")) + X(t / 60 | 0, "0", 2) + X(t % 60, "0", 2);
}
function Ot(e, t) {
	return X(e.getUTCDate(), t, 2);
}
function kt(e, t) {
	return X(e.getUTCHours(), t, 2);
}
function At(e, t) {
	return X(e.getUTCHours() % 12 || 12, t, 2);
}
function jt(e, t) {
	return X(1 + ye.count(q(e), e), t, 3);
}
function Mt(e, t) {
	return X(e.getUTCMilliseconds(), t, 3);
}
function Nt(e, t) {
	return Mt(e, t) + "000";
}
function Pt(e, t) {
	return X(e.getUTCMonth() + 1, t, 2);
}
function Ft(e, t) {
	return X(e.getUTCMinutes(), t, 2);
}
function It(e, t) {
	return X(e.getUTCSeconds(), t, 2);
}
function Lt(e) {
	var t = e.getUTCDay();
	return t === 0 ? 7 : t;
}
function Rt(e, t) {
	return X(H.count(q(e) - 1, e), t, 2);
}
function zt(e) {
	var t = e.getUTCDay();
	return t >= 4 || t === 0 ? W(e) : W.ceil(e);
}
function Bt(e, t) {
	return e = zt(e), X(W.count(q(e), e) + (q(e).getUTCDay() === 4), t, 2);
}
function Vt(e) {
	return e.getUTCDay();
}
function Ht(e, t) {
	return X(U.count(q(e) - 1, e), t, 2);
}
function Ut(e, t) {
	return X(e.getUTCFullYear() % 100, t, 2);
}
function Wt(e, t) {
	return e = zt(e), X(e.getUTCFullYear() % 100, t, 2);
}
function Gt(e, t) {
	return X(e.getUTCFullYear() % 1e4, t, 4);
}
function Kt(e, t) {
	var n = e.getUTCDay();
	return e = n >= 4 || n === 0 ? W(e) : W.ceil(e), X(e.getUTCFullYear() % 1e4, t, 4);
}
function qt() {
	return "+0000";
}
function Jt() {
	return "%";
}
function Yt(e) {
	return +e;
}
function Xt(e) {
	return Math.floor(e / 1e3);
}
//#endregion
//#region node_modules/d3-time-format/src/defaultLocale.js
var $, Zt;
Qt({
	dateTime: "%x, %X",
	date: "%-m/%-d/%Y",
	time: "%-I:%M:%S %p",
	periods: ["AM", "PM"],
	days: [
		"Sunday",
		"Monday",
		"Tuesday",
		"Wednesday",
		"Thursday",
		"Friday",
		"Saturday"
	],
	shortDays: [
		"Sun",
		"Mon",
		"Tue",
		"Wed",
		"Thu",
		"Fri",
		"Sat"
	],
	months: [
		"January",
		"February",
		"March",
		"April",
		"May",
		"June",
		"July",
		"August",
		"September",
		"October",
		"November",
		"December"
	],
	shortMonths: [
		"Jan",
		"Feb",
		"Mar",
		"Apr",
		"May",
		"Jun",
		"Jul",
		"Aug",
		"Sep",
		"Oct",
		"Nov",
		"Dec"
	]
});
function Qt(e) {
	return $ = Le(e), Zt = $.format, $.parse, $.utcFormat, $.utcParse, $;
}
//#endregion
//#region node_modules/d3-scale/src/time.js
function $t(e) {
	return new Date(e);
}
function en(e) {
	return e instanceof Date ? +e : +/* @__PURE__ */ new Date(+e);
}
function tn(e, t, n, r, i, a, o, s, c, l) {
	var u = le(), d = u.invert, f = u.domain, p = l(".%L"), m = l(":%S"), h = l("%I:%M"), g = l("%I %p"), ee = l("%a %d"), te = l("%b %d"), _ = l("%B"), v = l("%Y");
	function y(e) {
		return (c(e) < e ? p : s(e) < e ? m : o(e) < e ? h : a(e) < e ? g : r(e) < e ? i(e) < e ? ee : te : n(e) < e ? _ : v)(e);
	}
	return u.invert = function(e) {
		return new Date(d(e));
	}, u.domain = function(e) {
		return arguments.length ? f(Array.from(e, en)) : f().map($t);
	}, u.ticks = function(t) {
		var n = f();
		return e(n[0], n[n.length - 1], t ?? 10);
	}, u.tickFormat = function(e, t) {
		return t == null ? y : l(t);
	}, u.nice = function(e) {
		var n = f();
		return (!e || typeof e.range != "function") && (e = t(n[0], n[n.length - 1], e ?? 10)), e ? f(pe(n, e)) : u;
	}, u.copy = function() {
		return se(u, tn(e, t, n, r, i, a, o, s, c, l));
	}, u;
}
function nn() {
	return v.apply(tn(Ne, Pe, K, G, R, I, F, P, N, Zt).domain([new Date(2e3, 0, 1), new Date(2e3, 0, 2)]), arguments);
}
//#endregion
export { x as _, z as a, B as c, I as d, F as f, fe as g, O as h, Ce as i, xe as l, N as m, Zt as n, we as o, P as p, G as r, R as s, nn as t, Se as u, b as v };
