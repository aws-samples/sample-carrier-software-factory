import { Bt as e, Ft as t, It as n, _n as r, hn as i, yn as a } from "./host-DZ-_8Yp3.mjs";
//#region node_modules/react-virtuoso/dist/index.mjs
r();
var o = 0, s = 1, c = 2, l = 4;
function u(e) {
	return () => e;
}
function d(e) {
	e();
}
function f(e, t) {
	return (n) => e(t(n));
}
function p(e, t) {
	return () => e(t);
}
function m(e, t) {
	return (n) => e(t, n);
}
function h(e) {
	return e !== void 0;
}
function g(...e) {
	return () => {
		e.map(d);
	};
}
function _() {}
function v(e, t) {
	return t(e), e;
}
function y(e, t) {
	return t(e);
}
function b(...e) {
	return e;
}
function x(e, t) {
	return e(s, t);
}
function S(e, t) {
	e(o, t);
}
function C(e) {
	e(c);
}
function w(e) {
	return e(l);
}
function T(e, t) {
	return x(e, m(t, o));
}
function E(e, t) {
	let n = e(s, (e) => {
		n(), t(e);
	});
	return n;
}
function ee(e) {
	let t, n;
	return (r) => (i) => {
		t = i, n && clearTimeout(n), n = setTimeout(() => {
			r(t);
		}, e);
	};
}
function D(e, t) {
	return e === t;
}
function O(e = D) {
	let t;
	return (n) => (r) => {
		e(t, r) || (t = r, n(r));
	};
}
function k(e) {
	return (t) => (n) => {
		e(n) && t(n);
	};
}
function A(e) {
	return (t) => f(t, e);
}
function j(e) {
	return (t) => () => {
		t(e);
	};
}
function M(e, ...t) {
	let n = re(...t);
	return ((t, r) => {
		switch (t) {
			case c:
				C(e);
				return;
			case s: return x(e, n(r));
		}
	});
}
function N(e, t) {
	return (n) => (r) => {
		n(t = e(t, r));
	};
}
function te(e) {
	return (t) => (n) => {
		e > 0 ? e-- : t(n);
	};
}
function ne(e) {
	let t = null, n;
	return (r) => (i) => {
		t = i, !n && (n = setTimeout(() => {
			n = void 0, r(t);
		}, e));
	};
}
function P(...e) {
	let t = Array(e.length), n = 0, r = null, i = 2 ** e.length - 1;
	return e.forEach((e, a) => {
		let o = 2 ** a;
		x(e, (e) => {
			let s = n;
			n |= o, t[a] = e, s !== i && n === i && r && (r(), r = null);
		});
	}), (e) => (a) => {
		let o = () => {
			e([a].concat(t));
		};
		n === i ? o() : r = o;
	};
}
function re(...e) {
	return (t) => e.reduceRight(y, t);
}
function ie(e) {
	let t, n, r = () => t?.();
	return function(i, a) {
		switch (i) {
			case s: return a ? n === a ? void 0 : (r(), n = a, t = x(e, a), t) : (r(), _);
			case c:
				r(), n = null;
				return;
		}
	};
}
function F(e) {
	let t = e, n = L();
	return ((e, r) => {
		switch (e) {
			case o:
				t = r;
				break;
			case s:
				r(t);
				break;
			case l: return t;
		}
		return n(e, r);
	});
}
function I(e, t) {
	return v(F(t), (t) => T(e, t));
}
function L() {
	let e = [];
	return ((t, n) => {
		switch (t) {
			case o:
				e.slice().forEach((e) => {
					e(n);
				});
				return;
			case c:
				e.splice(0, e.length);
				return;
			case s: return e.push(n), () => {
				let t = e.indexOf(n);
				t > -1 && e.splice(t, 1);
			};
		}
	});
}
function R(e) {
	return v(L(), (t) => T(e, t));
}
function z(e, t = [], { singleton: n } = { singleton: !0 }) {
	return {
		constructor: e,
		dependencies: t,
		id: ae(),
		singleton: n
	};
}
var ae = () => Symbol();
function oe(e) {
	let t = /* @__PURE__ */ new Map(), n = ({ constructor: e, dependencies: r, id: i, singleton: a }) => {
		if (a && t.has(i)) return t.get(i);
		let o = e(r.map((e) => n(e)));
		return a && t.set(i, o), o;
	};
	return n(e);
}
function B(...e) {
	let t = L(), n = Array(e.length), r = 0, i = 2 ** e.length - 1;
	return e.forEach((e, a) => {
		let o = 2 ** a;
		x(e, (e) => {
			n[a] = e, r |= o, r === i && S(t, n);
		});
	}), function(e, a) {
		switch (e) {
			case c:
				C(t);
				return;
			case s: return r === i && a(n), x(t, a);
		}
	};
}
function V(e, t = D) {
	return M(e, O(t));
}
function se(...e) {
	return function(t, n) {
		switch (t) {
			case c: return;
			case s: return g(...e.map((e) => x(e, n)));
		}
	};
}
var H = {
	DEBUG: 0,
	INFO: 1,
	WARN: 2,
	ERROR: 3
}, ce = {
	[H.DEBUG]: "debug",
	[H.ERROR]: "error",
	[H.INFO]: "log",
	[H.WARN]: "warn"
}, le = () => typeof globalThis > "u" ? window : globalThis, U = z(() => {
	let e = F(H.ERROR);
	return {
		log: F((t, n, r = H.INFO) => {
			r >= (le().VIRTUOSO_LOG_LEVEL ?? w(e)) && console[ce[r]]("%creact-virtuoso: %c%s %o", "color: #0253b3; font-weight: bold", "color: initial", t, n);
		}),
		logLevel: e
	};
}, [], { singleton: !0 });
function W(e, t, n) {
	return ue(e, t, n).callbackRef;
}
function ue(e, t, n) {
	let r = a.useRef(null), i = (e) => {}, o = a.useMemo(() => typeof ResizeObserver < "u" ? new ResizeObserver((t) => {
		let r = () => {
			let n = t[0].target;
			n.offsetParent !== null && e(n);
		};
		n ? r() : requestAnimationFrame(r);
	}) : null, [e, n]);
	return i = (e) => {
		e && t ? (o?.observe(e), r.current = e) : (r.current && o?.unobserve(r.current), r.current = null);
	}, {
		callbackRef: i,
		ref: r
	};
}
function de(e, t, n, r, i, o, s, c, l) {
	return ue(a.useCallback((n) => {
		let a = fe(n.children, t, c ? "offsetWidth" : "offsetHeight", i), l = n.parentElement;
		for (; l.dataset.virtuosoScroller === void 0;) l = l.parentElement;
		let u = l.lastElementChild.dataset.viewportType === "window", d;
		u && (d = l.ownerDocument.defaultView);
		let f = s ? c ? s.scrollLeft : s.scrollTop : u ? c ? d.scrollX || d.document.documentElement.scrollLeft : d.scrollY || d.document.documentElement.scrollTop : c ? l.scrollLeft : l.scrollTop, p = s ? c ? s.scrollWidth : s.scrollHeight : u ? c ? d.document.documentElement.scrollWidth : d.document.documentElement.scrollHeight : c ? l.scrollWidth : l.scrollHeight, m = s ? c ? s.offsetWidth : s.offsetHeight : u ? c ? d.innerWidth : d.innerHeight : c ? l.offsetWidth : l.offsetHeight;
		r({
			scrollHeight: p,
			scrollTop: Math.max(f, 0),
			viewportHeight: m
		}), o?.(c ? pe("column-gap", getComputedStyle(n).columnGap, i) : pe("row-gap", getComputedStyle(n).rowGap, i)), a !== null && e(a);
	}, [
		e,
		t,
		i,
		o,
		s,
		r,
		c
	]), n, l);
}
function fe(e, t, n, r) {
	let i = e.length;
	if (i === 0) return null;
	let a = [];
	for (let o = 0; o < i; o++) {
		let i = e.item(o);
		if (i.dataset.index === void 0) continue;
		let s = parseInt(i.dataset.index), c = parseFloat(i.dataset.knownSize), l = t(i, n);
		if (l === 0 && r("Zero-sized element, this should not happen", { child: i }, H.ERROR), l === c) continue;
		let u = a[a.length - 1];
		a.length === 0 || u.size !== l || u.endIndex !== s - 1 ? a.push({
			endIndex: s,
			size: l,
			startIndex: s
		}) : a[a.length - 1].endIndex++;
	}
	return a;
}
function pe(e, t, n) {
	return t !== "normal" && t?.endsWith("px") !== !0 && n(`${e} was not resolved to pixel value correctly`, t, H.WARN), t === "normal" ? 0 : parseInt(t ?? "0", 10);
}
function me(e, t, n) {
	let r = a.useRef(null), i = a.useCallback((n) => {
		if (!n?.offsetParent) return;
		let i = n.getBoundingClientRect(), a = i.width, o, c;
		if (t) {
			let e = t.getBoundingClientRect(), n = i.top - e.top;
			c = e.height - Math.max(0, n), o = n + t.scrollTop;
		} else {
			let e = s.current.ownerDocument.defaultView;
			c = e.innerHeight - Math.max(0, i.top), o = i.top + e.scrollY;
		}
		r.current = {
			offsetTop: o,
			visibleHeight: c,
			visibleWidth: a
		}, e(r.current);
	}, [e, t]), { callbackRef: o, ref: s } = ue(i, !0, n), c = a.useCallback(() => {
		i(s.current);
	}, [i, s]);
	return a.useEffect(() => {
		if (t) {
			t.addEventListener("scroll", c);
			let e = new ResizeObserver(() => {
				requestAnimationFrame(c);
			});
			return e.observe(t), () => {
				t.removeEventListener("scroll", c), e.unobserve(t);
			};
		}
		let e = s.current?.ownerDocument.defaultView;
		return e?.addEventListener("scroll", c), e?.addEventListener("resize", c), () => {
			e?.removeEventListener("scroll", c), e?.removeEventListener("resize", c);
		};
	}, [
		c,
		t,
		s
	]), o;
}
var G = z(() => {
	let e = L(), t = L(), n = F(0), r = L(), i = F(0), a = L(), o = L(), s = F(0), c = F(0), l = F(0), u = F(0), d = L(), f = L(), p = F(!1), m = F(!1), h = F(!1);
	return T(M(e, A(({ scrollTop: e }) => e)), t), T(M(e, A(({ scrollHeight: e }) => e)), o), T(t, i), {
		deviation: n,
		fixedFooterHeight: l,
		fixedHeaderHeight: c,
		footerHeight: u,
		headerHeight: s,
		horizontalDirection: m,
		scrollBy: f,
		scrollContainerState: e,
		scrollHeight: o,
		scrollingInProgress: p,
		scrollTo: d,
		scrollTop: t,
		skipAnimationFrameInResizeObserver: h,
		smoothScrollTargetReached: r,
		statefulScrollTop: i,
		viewportHeight: a
	};
}, [], { singleton: !0 }), he = { lvl: 0 };
function ge(e, t) {
	let n = e.length;
	if (n === 0) return [];
	let { index: r, value: i } = t(e[0]), a = [];
	for (let o = 1; o < n; o++) {
		let { index: n, value: s } = t(e[o]);
		a.push({
			end: n - 1,
			start: r,
			value: i
		}), r = n, i = s;
	}
	return a.push({
		end: 1 / 0,
		start: r,
		value: i
	}), a;
}
function K(e) {
	return e === he;
}
function _e(e, t) {
	if (!K(e)) return t === e.k ? e.v : t < e.k ? _e(e.l, t) : _e(e.r, t);
}
function ve(e, t, n = "k") {
	if (K(e)) return [-1 / 0, void 0];
	if (Number(e[n]) === t) return [e.k, e.v];
	if (Number(e[n]) < t) {
		let r = ve(e.r, t, n);
		return r[0] === -1 / 0 ? [e.k, e.v] : r;
	}
	return ve(e.l, t, n);
}
function q(e, t, n) {
	return K(e) ? Oe(t, n, 1) : t === e.k ? J(e, {
		k: t,
		v: n
	}) : t < e.k ? ke(J(e, { l: q(e.l, t, n) })) : ke(J(e, { r: q(e.r, t, n) }));
}
function ye() {
	return he;
}
function be(e, t, n) {
	if (K(e)) return [];
	let r = ve(e, t)[0];
	return Me(Ce(e, r, n));
}
function xe(e, t) {
	if (K(e)) return he;
	let { k: n, l: r, r: i } = e;
	if (t === n) {
		if (K(r)) return i;
		if (K(i)) return r;
		let [t, n] = De(r);
		return we(J(e, {
			k: t,
			l: Te(r),
			v: n
		}));
	}
	return we(t < n ? J(e, { l: xe(r, t) }) : J(e, { r: xe(i, t) }));
}
function Se(e) {
	return K(e) ? [] : [
		...Se(e.l),
		{
			k: e.k,
			v: e.v
		},
		...Se(e.r)
	];
}
function Ce(e, t, n) {
	if (K(e)) return [];
	let { k: r, l: i, r: a, v: o } = e, s = [];
	return r > t && (s = s.concat(Ce(i, t, n))), r >= t && r <= n && s.push({
		k: r,
		v: o
	}), r <= n && (s = s.concat(Ce(a, t, n))), s;
}
function we(e) {
	let { l: t, lvl: n, r } = e;
	if (r.lvl >= n - 1 && t.lvl >= n - 1) return e;
	if (n > r.lvl + 1) {
		if (Ee(t)) return Ae(J(e, { lvl: n - 1 }));
		if (!K(t) && !K(t.r)) return J(t.r, {
			l: J(t, { r: t.r.l }),
			lvl: n,
			r: J(e, {
				l: t.r.r,
				lvl: n - 1
			})
		});
		throw Error("Unexpected empty nodes");
	}
	if (Ee(e)) return je(J(e, { lvl: n - 1 }));
	if (!K(r) && !K(r.l)) {
		let t = r.l, i = Ee(t) ? r.lvl - 1 : r.lvl;
		return J(t, {
			l: J(e, {
				lvl: n - 1,
				r: t.l
			}),
			lvl: t.lvl + 1,
			r: je(J(r, {
				l: t.r,
				lvl: i
			}))
		});
	}
	throw Error("Unexpected empty nodes");
}
function J(e, t) {
	return Oe(t.k === void 0 ? e.k : t.k, t.v === void 0 ? e.v : t.v, t.lvl === void 0 ? e.lvl : t.lvl, t.l === void 0 ? e.l : t.l, t.r === void 0 ? e.r : t.r);
}
function Te(e) {
	return K(e.r) ? e.l : we(J(e, { r: Te(e.r) }));
}
function Ee(e) {
	return K(e) || e.lvl > e.r.lvl;
}
function De(e) {
	return K(e.r) ? [e.k, e.v] : De(e.r);
}
function Oe(e, t, n, r = he, i = he) {
	return {
		k: e,
		l: r,
		lvl: n,
		r: i,
		v: t
	};
}
function ke(e) {
	return je(Ae(e));
}
function Ae(e) {
	let { l: t } = e;
	return !K(t) && t.lvl === e.lvl ? J(t, { r: J(e, { l: t.r }) }) : e;
}
function je(e) {
	let { lvl: t, r: n } = e;
	return !K(n) && !K(n.r) && n.lvl === t && n.r.lvl === t ? J(n, {
		l: J(e, { r: n.l }),
		lvl: t + 1
	}) : e;
}
function Me(e) {
	return ge(e, ({ k: e, v: t }) => ({
		index: e,
		value: t
	}));
}
function Ne(e, t) {
	return !!(e && e.startIndex === t.startIndex && e.endIndex === t.endIndex);
}
function Pe(e, t) {
	return !!(e && e[0] === t[0] && e[1] === t[1]);
}
var Fe = z(() => ({ recalcInProgress: F(!1) }), [], { singleton: !0 });
function Ie(e, t, n) {
	return e[Le(e, t, n)];
}
function Le(e, t, n, r = 0) {
	let i = e.length - 1;
	for (; r <= i;) {
		let a = Math.floor((r + i) / 2), o = e[a], s = n(o, t);
		if (s === 0) return a;
		if (s === -1) {
			if (i - r < 2) return a - 1;
			i = a - 1;
		} else {
			if (i === r) return a;
			r = a + 1;
		}
	}
	throw Error(`Failed binary finding record in array - ${e.join(",")}, searched for ${t}`);
}
function Re(e, t, n, r) {
	let i = Le(e, t, r), a = Le(e, n, r, i);
	return e.slice(i, a + 1);
}
function ze(e, t) {
	return Math.round(e.getBoundingClientRect()[t]);
}
function Be(e) {
	return !K(e.groupOffsetTree);
}
function Ve({ index: e }, t) {
	return t === e ? 0 : t < e ? -1 : 1;
}
function He() {
	return {
		groupIndices: [],
		groupOffsetTree: ye(),
		lastIndex: 0,
		lastOffset: 0,
		lastSize: 0,
		offsetTree: [],
		sizeTree: ye()
	};
}
function Ue(e, t) {
	let n = K(e) ? 0 : 1 / 0;
	for (let r of t) {
		let { endIndex: t, size: i, startIndex: a } = r;
		if (n = Math.min(n, a), K(e)) {
			e = q(e, 0, i);
			continue;
		}
		let o = be(e, a - 1, t + 1);
		if (o.some(tt(r))) continue;
		let s = !1, c = !1;
		for (let { end: n, start: r, value: a } of o) s ? (t >= r || i === a) && (e = xe(e, r)) : (c = a !== i, s = !0), n > t && t >= r && a !== i && (e = q(e, t + 1, a));
		c && (e = q(e, a, i));
	}
	return [e, n];
}
function We(e) {
	return typeof e.groupIndex < "u";
}
function Ge({ offset: e }, t) {
	return t === e ? 0 : t < e ? -1 : 1;
}
function Ke(e, t, n) {
	if (t.length === 0) return 0;
	let { index: r, offset: i, size: a } = Ie(t, e, Ve), o = e - r, s = a * o + (o - 1) * n + i;
	return s > 0 ? s + n : s;
}
function qe(e, t) {
	if (!Be(t)) return e;
	let n = 0;
	for (; t.groupIndices[n] <= e + n;) n++;
	return e + n;
}
function Je(e, t, n) {
	if (We(e)) return t.groupIndices[e.groupIndex] + 1;
	let r = qe(e.index === "LAST" ? n : e.index, t);
	return r = Math.max(0, r, Math.min(n, r)), r;
}
function Ye(e, t, n, r = 0) {
	return r > 0 && (t = Math.max(t, Ie(e, r, Ve).offset)), ge(Re(e, t, n, Ge), et);
}
function Xe(e, [t, n, r, i]) {
	t.length > 0 && r("received item sizes", t, H.DEBUG);
	let a = e.sizeTree, o = a, s = 0;
	if (n.length > 0 && K(a) && t.length === 2) {
		let e = t[0].size, r = t[1].size;
		o = n.reduce((t, n) => q(q(t, n, e), n + 1, r), o);
	} else [o, s] = Ue(o, t);
	if (o === a) return e;
	let { lastIndex: c, lastOffset: l, lastSize: u, offsetTree: d } = $e(e.offsetTree, s, o, i);
	return {
		groupIndices: n,
		groupOffsetTree: n.reduce((e, t) => q(e, t, Ke(t, d, i)), ye()),
		lastIndex: c,
		lastOffset: l,
		lastSize: u,
		offsetTree: d,
		sizeTree: o
	};
}
function Ze(e) {
	return Se(e).map(({ k: e, v: t }, n, r) => {
		let i = r[n + 1];
		return {
			endIndex: i === void 0 ? 1 / 0 : i.k - 1,
			size: t,
			startIndex: e
		};
	});
}
function Qe(e, t) {
	let n = 0, r = 0;
	for (; n < e;) n += t[r + 1] - t[r] - 1, r++;
	return r - (n === e ? 0 : 1);
}
function $e(e, t, n, r) {
	let i = e, a = 0, o = 0, s = 0, c = 0;
	if (t !== 0) {
		c = Le(i, t - 1, Ve), s = i[c].offset;
		let e = ve(n, t - 1);
		a = e[0], o = e[1], i.length && i[c].size === ve(n, t)[1] && --c, i = i.slice(0, c + 1);
	} else i = [];
	for (let { start: e, value: c } of be(n, t, 1 / 0)) {
		let t = e - a, n = t * o + s + t * r;
		i.push({
			index: e,
			offset: n,
			size: c
		}), a = e, s = n, o = c;
	}
	return {
		lastIndex: a,
		lastOffset: s,
		lastSize: o,
		offsetTree: i
	};
}
function et(e) {
	return {
		index: e.index,
		value: e
	};
}
function tt(e) {
	let { endIndex: t, size: n, startIndex: r } = e;
	return (e) => e.start === r && (e.end === t || e.end === 1 / 0) && e.value === n;
}
var nt = {
	offsetHeight: "height",
	offsetWidth: "width"
}, rt = z(([{ log: e }, { recalcInProgress: t }]) => {
	let n = L(), r = L(), i = I(r, 0), a = L(), o = L(), s = F(0), c = F([]), l = F(void 0), u = F(void 0), d = F(void 0), f = F(void 0), p = F((e, t) => ze(e, nt[t])), m = F(void 0), h = F(0), g = He(), _ = I(M(n, P(c, e, h), N(Xe, g), O()), g), v = I(M(c, O(), N((e, t) => ({
		current: t,
		prev: e.current
	}), {
		current: [],
		prev: []
	}), A(({ prev: e }) => e)), []);
	T(M(c, k((e) => e.length > 0), P(_, h), A(([e, t, n]) => {
		let r = e.reduce((e, r, i) => q(e, r, Ke(r, t.offsetTree, n) || i), ye());
		return {
			...t,
			groupIndices: e,
			groupOffsetTree: r
		};
	})), _), T(M(r, P(_), k(([e, { lastIndex: t }]) => e < t), A(([e, { lastIndex: t, lastSize: n }]) => [{
		endIndex: t,
		size: n,
		startIndex: e
	}])), n), T(l, u);
	let y = I(M(l, A((e) => e === void 0)), !0);
	T(M(u, k((e) => e !== void 0 && K(w(_).sizeTree)), A((e) => {
		let t = w(d), n = w(c).length > 0;
		return t !== void 0 && t !== 0 ? n ? [{
			endIndex: 0,
			size: t,
			startIndex: 0
		}, {
			endIndex: 1,
			size: e,
			startIndex: 1
		}] : [] : [{
			endIndex: 0,
			size: e,
			startIndex: 0
		}];
	})), n), T(M(f, k((e) => e !== void 0 && e.length > 0 && K(w(_).sizeTree)), A((e) => {
		let t = [], n = e[0], r = 0;
		for (let i = 1; i < e.length; i++) {
			let a = e[i];
			a !== n && (t.push({
				endIndex: i - 1,
				size: n,
				startIndex: r
			}), n = a, r = i);
		}
		return t.push({
			endIndex: e.length - 1,
			size: n,
			startIndex: r
		}), t;
	})), n), T(M(c, P(d, u), k(([, e, t]) => e !== void 0 && t !== void 0), A(([e, t, n]) => {
		let r = [];
		for (let i = 0; i < e.length; i++) {
			let a = e[i], o = e[i + 1];
			r.push({
				startIndex: a,
				endIndex: a,
				size: t
			}), o !== void 0 && r.push({
				startIndex: a + 1,
				endIndex: o - 1,
				size: n
			});
		}
		return r;
	})), n);
	let b = R(M(n, P(_), N(({ sizes: e }, [t, n]) => ({
		changed: n !== e,
		sizes: n
	}), {
		changed: !1,
		sizes: g
	}), A((e) => e.changed)));
	x(M(s, N((e, t) => ({
		diff: e.prev - t,
		prev: t
	}), {
		diff: 0,
		prev: 0
	}), A((e) => e.diff)), (e) => {
		let { groupIndices: n } = w(_);
		if (e > 0) S(t, !0), S(a, e + Qe(e, n));
		else if (e < 0) {
			let t = w(v);
			t.length > 0 && (e -= Qe(-e, t)), S(o, e);
		}
	}), x(M(s, P(e)), ([e, t]) => {
		e < 0 && t("`firstItemIndex` prop should not be set to less than zero. If you don't know the total count, just use a very high value", { firstItemIndex: s }, H.ERROR);
	});
	let C = R(a);
	T(M(a, P(_), A(([e, t]) => {
		let n = t.groupIndices.length > 0, r = [], i = t.lastSize;
		if (n) {
			let n = _e(t.sizeTree, 0), a = 0, o = 0;
			for (; a < e;) {
				let e = t.groupIndices[o], s = t.groupIndices.length === o + 1 ? 1 / 0 : t.groupIndices[o + 1] - e - 1;
				r.push({
					endIndex: e,
					size: n,
					startIndex: e
				}), r.push({
					endIndex: e + 1 + s - 1,
					size: i,
					startIndex: e + 1
				}), o++, a += s + 1;
			}
			let s = Se(t.sizeTree);
			return a !== e && s.shift(), s.reduce((t, { k: n, v: r }) => {
				let i = t.ranges;
				return t.prevSize !== 0 && (i = [...t.ranges, {
					endIndex: n + e - 1,
					size: t.prevSize,
					startIndex: t.prevIndex
				}]), {
					prevIndex: n + e,
					prevSize: r,
					ranges: i
				};
			}, {
				prevIndex: e,
				prevSize: 0,
				ranges: r
			}).ranges;
		}
		return Se(t.sizeTree).reduce((t, { k: n, v: r }) => ({
			prevIndex: n + e,
			prevSize: r,
			ranges: [...t.ranges, {
				endIndex: n + e - 1,
				size: t.prevSize,
				startIndex: t.prevIndex
			}]
		}), {
			prevIndex: 0,
			prevSize: i,
			ranges: []
		}).ranges;
	})), n);
	let E = R(M(o, P(_, h), A(([e, { offsetTree: t }, n]) => Ke(-e, t, n))));
	return T(M(o, P(_, h), A(([e, t, n]) => {
		if (t.groupIndices.length > 0) {
			if (K(t.sizeTree)) return t;
			let r = ye(), i = w(v), a = 0, o = 0, s = 0;
			for (; a < -e;) {
				s = i[o];
				let e = i[o + 1] - s - 1;
				o++, a += e + 1;
			}
			if (r = Se(t.sizeTree).reduce((t, { k: n, v: r }) => q(t, Math.max(0, n + e), r), r), a !== -e) {
				let n = _e(t.sizeTree, s);
				r = q(r, 0, n);
				let i = ve(t.sizeTree, -e + 1)[1];
				r = q(r, 1, i);
			}
			return {
				...t,
				sizeTree: r,
				...$e(t.offsetTree, 0, r, n)
			};
		}
		let r = Se(t.sizeTree).reduce((t, { k: n, v: r }) => q(t, Math.max(0, n + e), r), ye());
		return {
			...t,
			sizeTree: r,
			...$e(t.offsetTree, 0, r, n)
		};
	})), _), {
		beforeUnshiftWith: C,
		data: m,
		defaultItemSize: u,
		firstItemIndex: s,
		fixedItemSize: l,
		fixedGroupSize: d,
		gap: h,
		groupIndices: c,
		heightEstimates: f,
		itemSize: p,
		listRefresh: b,
		shiftWith: o,
		shiftWithOffset: E,
		sizeRanges: n,
		sizes: _,
		statefulTotalCount: i,
		totalCount: r,
		trackItemSizes: y,
		unshiftWith: a
	};
}, b(U, Fe), { singleton: !0 });
function it(e) {
	return e.reduce((e, t) => (e.groupIndices.push(e.totalCount), e.totalCount += t + 1, e), {
		groupIndices: [],
		totalCount: 0
	});
}
var at = z(([{ groupIndices: e, sizes: t, totalCount: n }, { headerHeight: r, scrollTop: i }]) => {
	let a = L(), o = L(), s = R(M(a, A(it)));
	return T(M(s, A((e) => e.totalCount)), n), T(M(s, A((e) => e.groupIndices)), e), T(M(B(i, t, r), k(([e, t]) => Be(t)), A(([e, t, n]) => ve(t.groupOffsetTree, Math.max(e - n, 0), "v")[0]), O(), A((e) => [e])), o), {
		groupCounts: a,
		topItemsIndexes: o
	};
}, b(rt, G)), ot = z(([{ log: e }]) => {
	let t = F(!1), n = R(M(t, k((e) => e), O()));
	return x(t, (t) => {
		t && w(e)("props updated", {}, H.DEBUG);
	}), {
		didMount: n,
		propsReady: t
	};
}, b(U), { singleton: !0 }), st = typeof document < "u" && "scrollBehavior" in document.documentElement.style;
function ct(e) {
	let t = typeof e == "number" ? { index: e } : e;
	return t.align ||= "start", (!t.behavior || !st) && (t.behavior = "auto"), t.offset === void 0 && (t.offset = 0), t;
}
var lt = z(([{ gap: e, listRefresh: t, sizes: n, totalCount: r }, { fixedFooterHeight: i, fixedHeaderHeight: a, footerHeight: o, headerHeight: s, scrollingInProgress: c, scrollTo: l, smoothScrollTargetReached: u, viewportHeight: d }, { log: f }]) => {
	let p = L(), m = L(), h = F(0), g = null, _ = null, v = null;
	function y() {
		g !== null && (g(), g = null), v !== null && (v(), v = null), _ &&= (clearTimeout(_), null), S(c, !1);
	}
	return T(M(p, P(n, d, r, h, s, o, f), P(e, a, i), A(([[e, n, r, i, a, o, s, l], d, f, h]) => {
		let b = ct(e), { align: C, behavior: w, offset: T } = b, ee = i - 1, D = Je(b, n, ee), O = Ke(D, n.offsetTree, d) + o;
		C === "end" ? (O += f + ve(n.sizeTree, D)[1] - r + h, D === ee && (O += s)) : C === "center" ? O += (f + ve(n.sizeTree, D)[1] - r + h) / 2 : O -= a, T !== void 0 && T !== 0 && (O += T);
		let k = (t) => {
			y(), t ? (l("retrying to scroll to", { location: e }, H.DEBUG), S(p, e)) : (S(m, !0), l("list did not change, scroll successful", {}, H.DEBUG));
		};
		if (y(), w === "smooth") {
			let e = !1;
			v = x(t, (t) => {
				e ||= t;
			}), g = E(u, () => {
				k(e);
			});
		} else g = E(M(t, ut(150)), k);
		return _ = setTimeout(() => {
			y();
		}, 1200), S(c, !0), l("scrolling from index to", {
			behavior: w,
			index: D,
			top: O
		}, H.DEBUG), {
			behavior: w,
			top: O
		};
	})), l), {
		scrollTargetReached: m,
		scrollToIndex: p,
		topListHeight: h
	};
}, b(rt, G, U), { singleton: !0 });
function ut(e) {
	return (t) => {
		let n = setTimeout(() => {
			t(!1);
		}, e);
		return (e) => {
			e && (t(!0), clearTimeout(n));
		};
	};
}
function dt(e, t) {
	e === 0 ? t() : requestAnimationFrame(() => {
		dt(e - 1, t);
	});
}
function ft(e, t) {
	let n = t - 1;
	return typeof e == "number" ? e : e.index === "LAST" ? n : e.index;
}
var pt = z(([{ defaultItemSize: e, listRefresh: t, sizes: n }, { scrollTop: r }, { scrollTargetReached: i, scrollToIndex: a }, { didMount: o }]) => {
	let s = F(!0), c = F(0), l = F(!0);
	return T(M(o, P(c), k(([e, t]) => t !== 0), j(!1)), s), T(M(o, P(c), k(([e, t]) => t !== 0), j(!1)), l), x(M(B(t, o), P(s, n, e, l), k(([[, e], t, { sizeTree: n }, r, i]) => e && (!K(n) || h(r)) && !t && !i), P(c)), ([, e]) => {
		E(i, () => {
			S(l, !0);
		}), dt(4, () => {
			E(r, () => {
				S(s, !0);
			}), S(a, e);
		});
	}), {
		initialItemFinalLocationReached: l,
		initialTopMostItemIndex: c,
		scrolledToInitialItem: s
	};
}, b(rt, G, lt, ot), { singleton: !0 });
function mt(e, t) {
	return Math.abs(e - t) < 1.01;
}
var ht = "up", gt = "down", _t = "none", vt = {
	atBottom: !1,
	notAtBottomBecause: "NOT_SHOWING_LAST_ITEM",
	state: {
		offsetBottom: 0,
		scrollHeight: 0,
		scrollTop: 0,
		viewportHeight: 0
	}
}, yt = 0, bt = z(([{ footerHeight: e, headerHeight: t, scrollBy: n, scrollContainerState: r, scrollTop: i, viewportHeight: a }]) => {
	let o = F(!1), s = F(!0), c = L(), l = L(), u = F(4), d = F(yt), f = I(M(se(M(V(i), te(1), j(!0)), M(V(i), te(1), j(!1), ee(100))), O()), !1), p = I(M(se(M(n, j(!0)), M(n, j(!1), ee(200))), O()), !1);
	T(M(B(V(i), V(d)), A(([e, t]) => e <= t), O()), s), T(M(s, ne(50)), l);
	let m = R(M(B(r, V(a), V(t), V(e), V(u)), N((e, [{ scrollHeight: t, scrollTop: n }, r, i, a, o]) => {
		let s = n + r - t > -o, c = {
			scrollHeight: t,
			scrollTop: n,
			viewportHeight: r
		};
		if (s) {
			let t, r;
			return n > e.state.scrollTop ? (t = "SCROLLED_DOWN", r = e.state.scrollTop - n) : (t = "SIZE_DECREASED", r = e.state.scrollTop - n || e.scrollTopDelta), {
				atBottom: !0,
				atBottomBecause: t,
				scrollTopDelta: r,
				state: c
			};
		}
		let l;
		return l = c.scrollHeight > e.state.scrollHeight ? "SIZE_INCREASED" : r < e.state.viewportHeight ? "VIEWPORT_HEIGHT_DECREASING" : n < e.state.scrollTop ? "SCROLLING_UPWARDS" : "NOT_FULLY_SCROLLED_TO_LAST_ITEM_BOTTOM", {
			atBottom: !1,
			notAtBottomBecause: l,
			state: c
		};
	}, vt), O((e, t) => e !== void 0 && e.atBottom === t.atBottom))), h = I(M(r, N((e, { scrollHeight: t, scrollTop: n, viewportHeight: r }) => {
		if (!mt(e.scrollHeight, t)) {
			let i = t - (n + r) < 1;
			return e.scrollTop !== n && i ? {
				changed: !0,
				jump: e.scrollTop - n,
				scrollHeight: t,
				scrollTop: n
			} : {
				changed: !0,
				jump: 0,
				scrollHeight: t,
				scrollTop: n
			};
		}
		return {
			changed: !1,
			jump: 0,
			scrollHeight: t,
			scrollTop: n
		};
	}, {
		changed: !1,
		jump: 0,
		scrollHeight: 0,
		scrollTop: 0
	}), k((e) => e.changed), A((e) => e.jump)), 0);
	T(M(m, A((e) => e.atBottom)), o), T(M(o, ne(50)), c);
	let g = F(gt);
	T(M(r, A(({ scrollTop: e }) => e), O(), N((e, t) => w(p) ? {
		direction: e.direction,
		prevScrollTop: t
	} : {
		direction: t < e.prevScrollTop ? ht : gt,
		prevScrollTop: t
	}, {
		direction: gt,
		prevScrollTop: 0
	}), A((e) => e.direction)), g), T(M(r, ne(50), j(_t)), g);
	let _ = F(0);
	return T(M(f, k((e) => !e), j(0)), _), T(M(i, ne(100), P(f), k(([e, t]) => t), N(([e, t], [n]) => [t, n], [0, 0]), A(([e, t]) => t - e)), _), {
		atBottomState: m,
		atBottomStateChange: c,
		atBottomThreshold: u,
		atTopStateChange: l,
		atTopThreshold: d,
		isAtBottom: o,
		isAtTop: s,
		isScrolling: f,
		lastJumpDueToItemResize: h,
		scrollDirection: g,
		scrollVelocity: _
	};
}, b(G)), xt = "top", St = "bottom", Ct = "none";
function wt(e, t, n) {
	return typeof e == "number" ? n === ht && t === xt || n === gt && t === St ? e : 0 : n === ht ? t === xt ? e.main : e.reverse : t === St ? e.main : e.reverse;
}
function Tt(e, t) {
	return typeof e == "number" ? e : e[t] ?? 0;
}
var Et = z(([{ deviation: e, fixedHeaderHeight: t, headerHeight: n, scrollTop: r, viewportHeight: i }]) => {
	let a = L(), o = F(0), s = F(0), c = F(0);
	return {
		increaseViewportBy: s,
		listBoundary: a,
		overscan: c,
		topListHeight: o,
		visibleRange: I(M(B(V(r), V(i), V(n), V(a, Pe), V(c), V(o), V(t), V(e), V(s)), A(([e, t, n, [r, i], a, o, s, c, l]) => {
			let u = e - c, d = o + s, f = Math.max(n - u, 0), p = Ct, m = Tt(l, xt), h = Tt(l, St);
			return r -= c, r += n + s, i += n + s, i -= c, r > e + d - m && (p = ht), i < e - f + t + h && (p = gt), p === Ct ? null : [Math.max(u - n - wt(a, xt, p) - m, 0), u - f - s + t + wt(a, St, p) + h];
		}), k((e) => e !== null), O(Pe)), [0, 0])
	};
}, b(G), { singleton: !0 });
function Dt(e, t, n) {
	if (Be(t)) {
		let r = qe(e, t);
		return [{
			index: ve(t.groupOffsetTree, r)[0],
			offset: 0,
			size: 0
		}, {
			data: n?.[0],
			index: r,
			offset: 0,
			size: 0
		}];
	}
	return [{
		data: n?.[0],
		index: e,
		offset: 0,
		size: 0
	}];
}
var Ot = {
	bottom: 0,
	firstItemIndex: 0,
	items: [],
	offsetBottom: 0,
	offsetTop: 0,
	top: 0,
	topItems: [],
	topListHeight: 0,
	totalCount: 0
};
function kt(e, t, n, r, i, a) {
	let { lastIndex: o, lastOffset: s, lastSize: c } = i, l = 0, u = 0;
	if (e.length > 0) {
		l = e[0].offset;
		let t = e[e.length - 1];
		u = t.offset + t.size;
	}
	let d = n - o, f = s + d * c + (d - 1) * r, p = l, m = f - u;
	return {
		bottom: u,
		firstItemIndex: a,
		items: jt(e, i, a),
		offsetBottom: m,
		offsetTop: l,
		top: p,
		topItems: jt(t, i, a),
		topListHeight: t.reduce((e, t) => t.size + e, 0),
		totalCount: n
	};
}
function At(e, t, n, r, i, a) {
	let o = 0;
	if (n.groupIndices.length > 0) for (let t of n.groupIndices) {
		if (t - o >= e) break;
		o++;
	}
	let s = e + o, c = ft(t, s);
	return kt(Array.from({ length: s }).map((e, t) => ({
		data: a[t + c],
		index: t + c,
		offset: 0,
		size: 0
	})), [], s, i, n, r);
}
function jt(e, t, n) {
	if (e.length === 0) return [];
	if (!Be(t)) return e.map((e) => ({
		...e,
		index: e.index + n,
		originalIndex: e.index
	}));
	let r = e[0].index, i = e[e.length - 1].index, a = [], o = be(t.groupOffsetTree, r, i), s, c = 0;
	for (let r of e) {
		(!s || s.end < r.index) && (s = o.shift(), c = t.groupIndices.indexOf(s.start));
		let e;
		e = r.index === s.start ? {
			index: c,
			type: "group"
		} : {
			groupIndex: c,
			index: r.index - (c + 1) + n
		}, a.push({
			...e,
			data: r.data,
			offset: r.offset,
			originalIndex: r.index,
			size: r.size
		});
	}
	return a;
}
function Mt(e, t) {
	return e === void 0 ? 0 : typeof e == "number" ? e : e[t] ?? 0;
}
var Nt = z(([{ data: e, firstItemIndex: t, gap: n, sizes: r, totalCount: i }, a, { listBoundary: o, topListHeight: s, visibleRange: c }, { initialTopMostItemIndex: l, scrolledToInitialItem: u }, { topListHeight: d }, f, { didMount: p }, { recalcInProgress: m }]) => {
	let g = F([]), _ = F(0), y = L(), b = F(0);
	T(a.topItemsIndexes, g);
	let x = I(M(B(p, m, V(c, Pe), V(i), V(r), V(l), u, V(g), V(t), V(n), V(b), e), k(([e, t, , n, , , , , , , , r]) => {
		let i = r !== void 0 && r.length !== n;
		return e && !t && !i;
	}), A(([, , [e, t], n, r, i, a, o, s, c, l, u]) => {
		let d = r, { offsetTree: f, sizeTree: p } = d, m = w(_);
		if (n === 0) return {
			...Ot,
			totalCount: n
		};
		if (e === 0 && t === 0) return m === 0 ? {
			...Ot,
			totalCount: n
		} : At(m, i, r, s, c, u || []);
		if (K(p)) return m > 0 ? null : kt(Dt(ft(i, n), d, u), [], n, c, d, s);
		let h = [];
		if (o.length > 0) {
			let e = o[0], t = o[o.length - 1], n = 0;
			for (let r of be(p, e, t)) {
				let i = r.value, a = Math.max(r.start, e), o = Math.min(r.end, t);
				for (let e = a; e <= o; e++) h.push({
					data: u?.[e],
					index: e,
					offset: n,
					size: i
				}), n += i;
			}
		}
		if (!a) return kt([], h, n, c, d, s);
		let g = o.length > 0 ? o[o.length - 1] + 1 : 0, y = Ye(f, e, t, g);
		if (y.length === 0) return null;
		let b = n - 1, x = v([], (n) => {
			for (let r of y) {
				let i = r.value, a = i.offset, o = r.start, s = i.size;
				if (i.offset < e) {
					o += Math.floor((e - i.offset + c) / (s + c));
					let t = o - r.start;
					a += t * s + t * c;
				}
				o < g && (a += (g - o) * s, o = g);
				let l = Math.min(r.end, b);
				for (let e = o; e <= l && !(a >= t); e++) n.push({
					data: u?.[e],
					index: e,
					offset: a,
					size: s
				}), a += s + c;
			}
		}), S = Mt(l, xt), C = Mt(l, St);
		if (x.length > 0 && (S > 0 || C > 0)) {
			let e = x[0], t = x[x.length - 1];
			if (S > 0 && e.index > g) {
				let t = Math.min(S, e.index - g), n = [], r = e.offset;
				for (let i = e.index - 1; i >= e.index - t; i--) {
					let t = be(p, i, i)[0]?.value ?? e.size;
					r -= t + c, n.unshift({
						data: u?.[i],
						index: i,
						offset: r,
						size: t
					});
				}
				x.unshift(...n);
			}
			if (C > 0 && t.index < b) {
				let e = Math.min(C, b - t.index), n = t.offset + t.size + c;
				for (let r = t.index + 1; r <= t.index + e; r++) {
					let e = be(p, r, r)[0]?.value ?? t.size;
					x.push({
						data: u?.[r],
						index: r,
						offset: n,
						size: e
					}), n += e + c;
				}
			}
		}
		return kt(x, h, n, c, d, s);
	}), k((e) => e !== null), O()), Ot);
	T(M(e, k(h), A((e) => e?.length)), i), T(M(x, A((e) => e.topListHeight)), d), T(d, s), T(M(x, A((e) => [e.top, e.bottom])), o), T(M(x, A((e) => e.items)), y);
	let S = R(M(x, k(({ items: e }) => e.length > 0), P(i, e), k(([{ items: e }, t]) => e[e.length - 1].originalIndex === t - 1), A(([, e, t]) => [e - 1, t]), O(Pe), A(([e]) => e))), C = R(M(x, ne(200), k(({ items: e, topItems: t }) => e.length > 0 && e[0].originalIndex === t.length), A(({ items: e }) => e[0].index), O()));
	return {
		endReached: S,
		initialItemCount: _,
		itemsRendered: y,
		listState: x,
		minOverscanItemCount: b,
		rangeChanged: R(M(x, k(({ items: e }) => e.length > 0), A(({ items: e }) => {
			let t = 0, n = e.length - 1;
			for (; e[t].type === "group" && t < n;) t++;
			for (; e[n].type === "group" && n > t;) n--;
			return {
				endIndex: e[n].index,
				startIndex: e[t].index
			};
		}), O(Ne))),
		startReached: C,
		topItemsIndexes: g,
		...f
	};
}, b(rt, at, Et, pt, lt, bt, ot, Fe), { singleton: !0 }), Pt = z(([{ fixedFooterHeight: e, fixedHeaderHeight: t, footerHeight: n, headerHeight: r }, { listState: i }]) => {
	let a = L(), o = I(M(B(n, e, r, t, i), A(([e, t, n, r, i]) => e + t + n + r + i.offsetBottom + i.bottom)), 0);
	return T(V(o), a), {
		totalListHeight: o,
		totalListHeightChanged: a
	};
}, b(G, Nt), { singleton: !0 }), Ft = z(([{ viewportHeight: e }, { totalListHeight: t }]) => {
	let n = F(!1);
	return {
		alignToBottom: n,
		paddingTopAddition: I(M(B(n, e, t), k(([e]) => e), A(([, e, t]) => Math.max(0, e - t)), ne(0), O()), 0)
	};
}, b(G, Pt), { singleton: !0 }), It = z(() => ({ context: F(null) })), Lt = ({ itemBottom: e, itemTop: t, locationParams: { align: n, behavior: r, ...i }, viewportBottom: a, viewportTop: o }) => t < o ? {
	...i,
	align: n ?? "start",
	...r === void 0 ? {} : { behavior: r }
} : e > a ? {
	...i,
	align: n ?? "end",
	...r === void 0 ? {} : { behavior: r }
} : null, Rt = z(([{ gap: e, sizes: t, totalCount: n }, { fixedFooterHeight: r, fixedHeaderHeight: i, headerHeight: a, scrollingInProgress: o, scrollTop: s, viewportHeight: c }, { scrollToIndex: l }]) => {
	let u = L();
	return T(M(u, P(t, c, n, a, i, r, s), P(e), A(([[e, t, n, r, i, a, s, c], l]) => {
		let { calculateViewLocation: u = Lt, done: d, ...f } = e, p = Je(e, t, r - 1), m = Ke(p, t.offsetTree, l) + i + a, h = m + ve(t.sizeTree, p)[1], g = c + a, _ = u({
			itemBottom: h,
			itemTop: m,
			locationParams: f,
			viewportBottom: c + n - s,
			viewportTop: g
		});
		return _ === null ? d?.() : d && E(M(o, k((e) => !e), te(w(o) ? 1 : 2)), d), _;
	}), k((e) => e !== null)), l), { scrollIntoView: u };
}, b(rt, G, lt, Nt, U), { singleton: !0 });
function zt(e) {
	return e === !1 ? !1 : e === "smooth" ? "smooth" : "auto";
}
var Bt = (e, t) => typeof e == "function" ? zt(e(t)) : t && zt(e), Vt = z(([{ listRefresh: e, totalCount: t, fixedItemSize: n, data: r }, { atBottomState: i, isAtBottom: a }, { scrollToIndex: o }, { scrolledToInitialItem: s }, { didMount: c, propsReady: l }, { log: u }, { scrollingInProgress: d }, { context: f }, { scrollIntoView: p }]) => {
	let m = F(!1), h = L(), g = null;
	function _(e) {
		S(o, {
			align: "end",
			behavior: e,
			index: "LAST"
		});
	}
	x(M(B(M(V(t), te(1)), c), P(V(m), a, s, d), A(([[e, t], n, r, i, a]) => {
		let o = t && i, s = "auto";
		return o && (s = Bt(n, r || a), o &&= s !== !1), {
			followOutputBehavior: s,
			shouldFollow: o,
			totalCount: e
		};
	}), k(({ shouldFollow: e }) => e)), ({ followOutputBehavior: t, totalCount: r }) => {
		g !== null && (g(), g = null), w(n) === void 0 ? g = E(e, () => {
			w(u)("following output to ", { totalCount: r }, H.DEBUG), _(t), g = null;
		}) : requestAnimationFrame(() => {
			w(u)("following output to ", { totalCount: r }, H.DEBUG), _(t);
		});
	});
	function v(e) {
		let t = E(i, (t) => {
			e && !t.atBottom && t.notAtBottomBecause === "SIZE_INCREASED" && g === null && (w(u)("scrolling to bottom due to increased size", {}, H.DEBUG), _("auto"));
		});
		setTimeout(t, 100);
	}
	x(M(B(V(m), t, l), k(([e, , t]) => e !== !1 && t), N(({ value: e }, [, t]) => ({
		refreshed: e === t,
		value: t
	}), {
		refreshed: !1,
		value: 0
	}), k(({ refreshed: e }) => e), P(m, t)), ([, e]) => {
		w(s) && v(e !== !1);
	}), x(h, () => {
		v(w(m) !== !1);
	}), x(B(V(m), i), ([e, t]) => {
		e !== !1 && !t.atBottom && t.notAtBottomBecause === "VIEWPORT_HEIGHT_DECREASING" && _("auto");
	});
	let y = F(null), b = L();
	return T(se(M(V(r), A((e) => e?.length ?? 0)), M(V(t))), b), x(M(B(M(b, te(1)), c), P(V(y), s, d, f), A(([[e, t], n, r, i, a]) => t && r && n?.({
		context: a,
		totalCount: e,
		scrollingInProgress: i
	})), k((e) => !!e), ne(0)), (t) => {
		g !== null && (g(), g = null), w(n) === void 0 ? g = E(e, () => {
			w(u)("scrolling into view", {}), S(p, t), g = null;
		}) : requestAnimationFrame(() => {
			w(u)("scrolling into view", {}), S(p, t);
		});
	}), {
		autoscrollToBottom: h,
		followOutput: m,
		scrollIntoViewOnChange: y
	};
}, b(rt, bt, lt, pt, ot, U, G, It, Rt)), Ht = z(([{ data: e, firstItemIndex: t, gap: n, sizes: r }, { initialTopMostItemIndex: i }, { initialItemCount: a, listState: o }, { didMount: s }]) => (T(M(s, P(a), k(([, e]) => e !== 0), P(i, r, t, n, e), A(([[, e], t, n, r, i, a = []]) => At(e, t, n, r, i, a))), o), {}), b(rt, pt, Nt, ot), { singleton: !0 }), Ut = z(([{ didMount: e }, { scrollTo: t }, { listState: n }]) => {
	let r = F(0);
	return x(M(e, P(r), k(([, e]) => e !== 0), A(([, e]) => ({ top: e }))), (e) => {
		E(M(n, te(1), k((e) => e.items.length > 1)), () => {
			requestAnimationFrame(() => {
				S(t, e);
			});
		});
	}), { initialScrollTop: r };
}, b(ot, G, Nt), { singleton: !0 }), Wt = z(([{ scrollVelocity: e }]) => {
	let t = F(!1), n = L(), r = F(!1);
	return T(M(e, P(r, t, n), k(([e, t]) => t !== !1 && t !== void 0), A(([e, t, n, r]) => {
		let { enter: i, exit: a } = t;
		if (n) {
			if (a(e, r)) return !1;
		} else if (i(e, r)) return !0;
		return n;
	}), O()), t), x(M(B(t, e, n), P(r)), ([[e, t, n], r]) => {
		e && r !== !1 && r !== void 0 && r.change && r.change(t, n);
	}), {
		isSeeking: t,
		scrollSeekConfiguration: r,
		scrollSeekRangeChanged: n,
		scrollVelocity: e
	};
}, b(bt), { singleton: !0 }), Gt = z(([{ scrollContainerState: e, scrollTo: t }]) => {
	let n = L(), r = L(), i = L(), a = F(!1), o = F(void 0);
	return T(M(B(n, r), A(([{ scrollHeight: e, scrollTop: t, viewportHeight: n }, { offsetTop: r }]) => ({
		scrollHeight: e,
		scrollTop: Math.max(0, t - r),
		viewportHeight: n
	}))), e), T(M(t, P(r), A(([e, { offsetTop: t }]) => ({
		...e,
		top: e.top + t
	}))), i), {
		customScrollParent: o,
		useWindowScroll: a,
		windowScrollContainerState: n,
		windowScrollTo: i,
		windowViewportRect: r
	};
}, b(G)), Kt = z(([{ sizeRanges: e, sizes: t }, { headerHeight: n, scrollTop: r }, { initialTopMostItemIndex: i }, { didMount: a }, { useWindowScroll: o, windowScrollContainerState: s, windowViewportRect: c }]) => {
	let l = L(), u = F(void 0), d = F(null), f = F(null);
	return T(s, d), T(c, f), x(M(l, P(t, r, o, d, f, n)), ([e, t, n, r, i, a, o]) => {
		let s = Ze(t.sizeTree);
		r && i !== null && a !== null && (n = i.scrollTop - a.offsetTop), n -= o, e({
			ranges: s,
			scrollTop: n
		});
	}), T(M(u, k(h), A(qt)), i), T(M(a, P(u), k(([, e]) => e !== void 0), O(), A(([, e]) => e.ranges)), e), {
		getState: l,
		restoreStateFrom: u
	};
}, b(rt, G, pt, ot, Gt));
function qt(e) {
	return {
		align: "start",
		index: 0,
		offset: e.scrollTop
	};
}
var Jt = z(([{ topItemsIndexes: e }]) => {
	let t = F(0);
	return T(M(t, k((e) => e >= 0), A((e) => Array.from({ length: e }).map((e, t) => t))), e), { topItemCount: t };
}, b(Nt));
function Yt(e) {
	let t = !1, n;
	return (() => (t || (t = !0, n = e()), n));
}
var Xt = Yt(() => /iP(ad|od|hone)/i.test(navigator.userAgent) && /WebKit/i.test(navigator.userAgent)), Zt = z(([{ data: e, defaultItemSize: t, firstItemIndex: n, fixedItemSize: r, fixedGroupSize: i, gap: a, groupIndices: o, heightEstimates: s, itemSize: c, sizeRanges: l, sizes: u, statefulTotalCount: d, totalCount: f, trackItemSizes: p }, { initialItemFinalLocationReached: m, initialTopMostItemIndex: h, scrolledToInitialItem: g }, _, v, y, b, { scrollToIndex: x }, S, { topItemCount: C }, { groupCounts: w }, E]) => {
	let { listState: ee, minOverscanItemCount: D, topItemsIndexes: O, rangeChanged: k, ...j } = b;
	return T(k, E.scrollSeekRangeChanged), T(M(E.windowViewportRect, A((e) => e.visibleHeight)), _.viewportHeight), {
		data: e,
		defaultItemHeight: t,
		firstItemIndex: n,
		fixedItemHeight: r,
		fixedGroupHeight: i,
		gap: a,
		groupCounts: w,
		heightEstimates: s,
		initialItemFinalLocationReached: m,
		initialTopMostItemIndex: h,
		scrolledToInitialItem: g,
		sizeRanges: l,
		topItemCount: C,
		topItemsIndexes: O,
		totalCount: f,
		...y,
		groupIndices: o,
		itemSize: c,
		listState: ee,
		minOverscanItemCount: D,
		scrollToIndex: x,
		statefulTotalCount: d,
		trackItemSizes: p,
		rangeChanged: k,
		...j,
		...E,
		..._,
		sizes: u,
		...v
	};
}, b(rt, pt, G, Kt, Vt, Nt, lt, z(([{ deviation: e, scrollBy: t, scrollingInProgress: n, scrollTop: r }, { isAtBottom: i, isScrolling: a, lastJumpDueToItemResize: o, scrollDirection: s }, { listState: c }, { beforeUnshiftWith: l, gap: u, shiftWithOffset: d, sizes: f }, { log: p }, { recalcInProgress: m }]) => {
	let h = R(M(c, P(o), N(([, e, t, n], [{ bottom: r, items: i, offsetBottom: a, totalCount: o }, s]) => {
		let c = r + a, l = 0;
		return t === o && e.length > 0 && i.length > 0 && (i[0].originalIndex === 0 && e[0].originalIndex === 0 || (l = c - n, l !== 0 && (l += s))), [
			l,
			i,
			o,
			c
		];
	}, [
		0,
		[],
		0,
		0
	]), k(([e]) => e !== 0), P(r, s, n, i, p, m), k(([, e, t, n, , , r]) => !r && !n && e !== 0 && t === ht), A(([[e], , , , , t]) => (t("Upward scrolling compensation", { amount: e }, H.DEBUG), e))));
	function g(n) {
		n > 0 ? (S(t, {
			behavior: "auto",
			top: -n
		}), S(e, 0)) : (S(e, 0), S(t, {
			behavior: "auto",
			top: -n
		}));
	}
	return x(M(h, P(e, a)), ([t, n, r]) => {
		r && Xt() ? S(e, n - t) : g(-t);
	}), x(M(B(I(a, !1), e, m), k(([e, t, n]) => !e && !n && t !== 0), A(([e, t]) => t), ne(1)), g), T(M(d, A((e) => ({ top: -e }))), t), x(M(l, P(f, u), A(([e, { groupIndices: t, lastSize: n, sizeTree: r }, i]) => {
		function a(e) {
			return e * (n + i);
		}
		if (t.length === 0) return a(e);
		let o = 0, s = _e(r, 0), c = 0, l = 0;
		for (; c < e;) {
			c++, o += s;
			let n = t.length === l + 1 ? 1 / 0 : t[l + 1] - t[l] - 1;
			c + n > e && (o -= s, n = e - c + 1), c += n, o += a(n), l++;
		}
		return o;
	})), (n) => {
		S(e, n), requestAnimationFrame(() => {
			S(t, { top: n }), requestAnimationFrame(() => {
				S(e, 0), S(m, !1);
			});
		});
	}), { deviation: e };
}, b(G, bt, Nt, rt, U, Fe)), Jt, at, z(([e, t, n, r, i, a, o, s, c, l, u]) => ({
	...e,
	...t,
	...n,
	...r,
	...i,
	...a,
	...o,
	...s,
	...c,
	...l,
	...u
}), b(Et, Ht, ot, Wt, Pt, Ut, Ft, Gt, Rt, U, It))));
function Qt(e, t) {
	let n = {}, r = {}, i = 0, a = e.length;
	for (; i < a;) r[e[i]] = 1, i += 1;
	for (let e in t) Object.hasOwn(r, e) || (n[e] = t[e]);
	return n;
}
var $t = typeof document < "u" ? a.useLayoutEffect : a.useEffect;
function en(e, n, r) {
	let i = Object.keys(n.required || {}), o = Object.keys(n.optional || {}), s = Object.keys(n.methods || {}), c = Object.keys(n.events || {}), l = a.createContext({});
	function d(e, t) {
		e.propsReady !== void 0 && S(e.propsReady, !1);
		for (let r of i) {
			let i = e[n.required[r]];
			S(i, t[r]);
		}
		for (let r of o) if (r in t) {
			let i = e[n.optional[r]];
			S(i, t[r]);
		}
		e.propsReady !== void 0 && S(e.propsReady, !0);
	}
	function f(e) {
		return s.reduce((t, r) => (t[r] = (t) => {
			let i = e[n.methods[r]];
			S(i, t);
		}, t), {});
	}
	function m(e) {
		return c.reduce((t, r) => (t[r] = ie(e[n.events[r]]), t), {});
	}
	return {
		Component: a.forwardRef(function(n, s) {
			let { children: h, ...g } = n, [_] = a.useState(() => v(oe(e), (e) => {
				d(e, g);
			})), [y] = a.useState(p(m, _));
			$t(() => {
				for (let e of c) e in g && x(y[e], g[e]);
				return () => {
					Object.values(y).map(C);
				};
			}, [
				g,
				y,
				_
			]), $t(() => {
				d(_, g);
			}), a.useImperativeHandle(s, u(f(_)));
			let b = r;
			return /* @__PURE__ */ t(l.Provider, {
				value: _,
				children: r === void 0 ? h : /* @__PURE__ */ t(b, {
					...Qt([
						...i,
						...o,
						...c
					], g),
					children: h
				})
			});
		}),
		useEmitter: (e, t) => {
			let n = a.useContext(l)[e];
			$t(() => x(n, t), [t, n]);
		},
		useEmitterValue: a.version.startsWith("18") ? (e) => {
			let t = a.useContext(l)[e], n = a.useCallback((e) => x(t, e), [t]);
			return a.useSyncExternalStore(n, () => w(t), () => w(t));
		} : (e) => {
			let t = a.useContext(l)[e], [n, r] = a.useState(p(w, t));
			return $t(() => x(t, (e) => {
				e !== n && r(u(e));
			}), [t, n]), n;
		},
		usePublisher: (e) => {
			let t = a.useContext(l);
			return a.useCallback((n) => {
				S(t[e], n);
			}, [t, e]);
		}
	};
}
var tn = a.createContext(void 0), nn = a.createContext(void 0), rn = "-webkit-sticky", an = "sticky", on = Yt(() => {
	if (typeof document > "u") return an;
	let e = document.createElement("div");
	return e.style.position = rn, e.style.position === rn ? rn : an;
}), sn = typeof document < "u" ? a.useLayoutEffect : a.useEffect;
function cn(e) {
	return "self" in e;
}
function ln(e) {
	return "body" in e;
}
function un(t, n, r, i = _, o, s) {
	let c = a.useRef(null), l = a.useRef(null), u = a.useRef(null), d = a.useCallback((r) => {
		let i, a, o, c = r.target;
		if (ln(c) || cn(c)) {
			let e = cn(c) ? c : c.defaultView;
			o = s === !0 ? e.scrollX : e.scrollY, i = s === !0 ? e.document.documentElement.scrollWidth : e.document.documentElement.scrollHeight, a = s === !0 ? e.innerWidth : e.innerHeight;
		} else o = s === !0 ? c.scrollLeft : c.scrollTop, i = s === !0 ? c.scrollWidth : c.scrollHeight, a = s === !0 ? c.offsetWidth : c.offsetHeight;
		let d = () => {
			t({
				scrollHeight: i,
				scrollTop: Math.max(o, 0),
				viewportHeight: a
			});
		};
		r.suppressFlushSync === !0 ? d() : e.flushSync(d), l.current !== null && (o === l.current || o <= 0 || o === i - a) && (l.current = null, n(!0), u.current &&= (clearTimeout(u.current), null));
	}, [
		t,
		n,
		s
	]);
	a.useEffect(() => {
		let e = o || c.current;
		return i(o || c.current), d({
			suppressFlushSync: !0,
			target: e
		}), e.addEventListener("scroll", d, { passive: !0 }), () => {
			i(null), e.removeEventListener("scroll", d);
		};
	}, [
		c,
		d,
		r,
		i,
		o
	]);
	function f(e) {
		let r = c.current;
		if (!r || (s === !0 ? "offsetWidth" in r && r.offsetWidth === 0 : "offsetHeight" in r && r.offsetHeight === 0)) return;
		let i = e.behavior === "smooth", a, o, d;
		cn(r) ? (o = Math.max(ze(r.document.documentElement, s === !0 ? "width" : "height"), s === !0 ? r.document.documentElement.scrollWidth : r.document.documentElement.scrollHeight), a = s === !0 ? r.innerWidth : r.innerHeight, d = s === !0 ? window.scrollX : window.scrollY) : (o = r[s === !0 ? "scrollWidth" : "scrollHeight"], a = ze(r, s === !0 ? "width" : "height"), d = r[s === !0 ? "scrollLeft" : "scrollTop"]);
		let f = o - a;
		e.top = Math.ceil(Math.max(Math.min(f, e.top), 0)), mt(a, o) || e.top === d ? (t({
			scrollHeight: o,
			scrollTop: d,
			viewportHeight: a
		}), i && n(!0)) : (i ? (l.current = e.top, u.current && clearTimeout(u.current), u.current = setTimeout(() => {
			u.current = null, l.current = null, n(!0);
		}, 1e3)) : l.current = null, s === !0 && (e = {
			...e.behavior === void 0 ? {} : { behavior: e.behavior },
			left: e.top
		}), r.scrollTo(e));
	}
	function p(e) {
		s === !0 && (e = {
			...e.behavior === void 0 ? {} : { behavior: e.behavior },
			...e.top === void 0 ? {} : { left: e.top }
		}), c.current.scrollBy(e);
	}
	return {
		scrollByCallback: p,
		scrollerRef: c,
		scrollToCallback: f
	};
}
function dn(e) {
	return e;
}
var fn = /* @__PURE__ */ z(([e, t]) => ({
	...e,
	...t
}), b(Zt, /* @__PURE__ */ z(() => {
	let e = F((e) => `Item ${e}`), t = F((e) => `Group ${e}`), n = F({}), r = F(dn), i = F("div"), a = F(_), o = (e, t = null) => I(M(n, A((t) => t[e]), O()), t);
	return {
		components: n,
		computeItemKey: r,
		EmptyPlaceholder: o("EmptyPlaceholder"),
		FooterComponent: o("Footer"),
		GroupComponent: o("Group", "div"),
		groupContent: t,
		HeaderComponent: o("Header"),
		HeaderFooterTag: i,
		ItemComponent: o("Item", "div"),
		itemContent: e,
		ListComponent: o("List", "div"),
		ScrollerComponent: o("Scroller", "div"),
		scrollerRef: a,
		ScrollSeekPlaceholder: o("ScrollSeekPlaceholder"),
		TopItemListComponent: o("TopItemList")
	};
}))), pn = ({ height: e }) => /* @__PURE__ */ t("div", { style: { height: e } }), mn = {
	overflowAnchor: "none",
	position: on(),
	zIndex: 1
}, hn = { overflowAnchor: "none" }, gn = {
	...hn,
	display: "inline-block",
	height: "100%"
}, _n = /* @__PURE__ */ a.memo(function({ showTopList: e = !1 }) {
	let n = X("listState"), r = Z("sizeRanges"), o = X("useWindowScroll"), s = X("customScrollParent"), c = Z("windowScrollContainerState"), l = Z("scrollContainerState"), u = s || o ? c : l, d = X("itemContent"), f = X("context"), p = X("groupContent"), m = X("trackItemSizes"), h = X("itemSize"), g = X("log"), v = Z("gap"), y = X("horizontalDirection"), { callbackRef: b } = de(r, h, m, e ? _ : u, g, v, s, y, X("skipAnimationFrameInResizeObserver")), [x, S] = a.useState(0);
	jn("deviation", (e) => {
		x !== e && S(e);
	});
	let C = X("EmptyPlaceholder"), w = X("ScrollSeekPlaceholder") ?? pn, T = X("ListComponent"), E = X("ItemComponent"), ee = X("GroupComponent"), D = X("computeItemKey"), O = X("isSeeking"), k = X("groupIndices").length > 0, A = X("alignToBottom"), j = X("initialItemFinalLocationReached"), M = e ? {} : {
		boxSizing: "border-box",
		...y ? {
			display: "inline-block",
			height: "100%",
			marginLeft: x === 0 ? A ? "auto" : 0 : x,
			paddingLeft: n.offsetTop,
			paddingRight: n.offsetBottom,
			whiteSpace: "nowrap"
		} : {
			marginTop: x === 0 ? A ? "auto" : 0 : x,
			paddingBottom: n.offsetBottom,
			paddingTop: n.offsetTop
		},
		...j ? {} : { visibility: "hidden" }
	};
	return !e && n.totalCount === 0 && C != null ? /* @__PURE__ */ t(C, { ...Y(C, f) }) : /* @__PURE__ */ t(T, {
		...Y(T, f),
		"data-testid": e ? "virtuoso-top-item-list" : "virtuoso-item-list",
		ref: b,
		style: M,
		children: (e ? n.topItems : n.items).map((e) => {
			let t = e.originalIndex, r = D(t + n.firstItemIndex, e.data, f);
			return O ? /* @__PURE__ */ i(w, {
				...Y(w, f),
				height: e.size,
				index: e.index,
				key: r,
				type: e.type || "item",
				...e.type === "group" ? {} : { groupIndex: e.groupIndex }
			}) : e.type === "group" ? /* @__PURE__ */ i(ee, {
				...Y(ee, f),
				"data-index": t,
				"data-item-index": e.index,
				"data-known-size": e.size,
				key: r,
				style: mn
			}, p(e.index, f)) : /* @__PURE__ */ i(E, {
				...Y(E, f),
				...Sn(E, e.data),
				"data-index": t,
				"data-item-group-index": e.groupIndex,
				"data-item-index": e.index,
				"data-known-size": e.size,
				key: r,
				style: y ? gn : hn
			}, k ? d(e.index, e.groupIndex, e.data, f) : d(e.index, e.data, f));
		})
	});
}), vn = {
	height: "100%",
	outline: "none",
	overflowY: "auto",
	position: "relative",
	WebkitOverflowScrolling: "touch"
}, yn = {
	outline: "none",
	overflowX: "auto",
	position: "relative"
}, bn = (e) => ({
	height: "100%",
	position: "absolute",
	top: 0,
	width: "100%",
	...e ? {
		display: "flex",
		flexDirection: "column"
	} : void 0
}), xn = {
	position: on(),
	top: 0,
	width: "100%",
	zIndex: 1
};
function Y(e, t) {
	if (typeof e != "string") return { context: t };
}
function Sn(e, t) {
	return { item: typeof e == "string" ? void 0 : t };
}
var Cn = /* @__PURE__ */ a.memo(function() {
	let e = X("HeaderComponent"), n = Z("headerHeight"), r = X("HeaderFooterTag"), i = W(a.useMemo(() => (e) => {
		n(ze(e, "height"));
	}, [n]), !0, X("skipAnimationFrameInResizeObserver")), o = X("context");
	return e == null ? null : /* @__PURE__ */ t(r, {
		ref: i,
		children: /* @__PURE__ */ t(e, { ...Y(e, o) })
	});
}), wn = /* @__PURE__ */ a.memo(function() {
	let e = X("FooterComponent"), n = Z("footerHeight"), r = X("HeaderFooterTag"), i = W(a.useMemo(() => (e) => {
		n(ze(e, "height"));
	}, [n]), !0, X("skipAnimationFrameInResizeObserver")), o = X("context");
	return e == null ? null : /* @__PURE__ */ t(r, {
		ref: i,
		children: /* @__PURE__ */ t(e, { ...Y(e, o) })
	});
});
function Tn({ useEmitter: e, useEmitterValue: n, usePublisher: r }) {
	return a.memo(function({ children: i, style: a, context: o, ...s }) {
		let c = r("scrollContainerState"), l = n("ScrollerComponent"), u = r("smoothScrollTargetReached"), d = n("scrollerRef"), f = n("horizontalDirection") || !1, { scrollByCallback: p, scrollerRef: m, scrollToCallback: h } = un(c, u, l, d, void 0, f);
		return e("scrollTo", h), e("scrollBy", p), /* @__PURE__ */ t(l, {
			"data-testid": "virtuoso-scroller",
			"data-virtuoso-scroller": !0,
			ref: m,
			style: {
				...f ? yn : vn,
				...a
			},
			tabIndex: 0,
			...s,
			...Y(l, o),
			children: i
		});
	});
}
function En({ useEmitter: e, useEmitterValue: n, usePublisher: r }) {
	return a.memo(function({ children: i, style: o, context: s, ...c }) {
		let l = r("windowScrollContainerState"), u = n("ScrollerComponent"), d = r("smoothScrollTargetReached"), f = n("totalListHeight"), p = n("deviation"), m = n("customScrollParent"), h = a.useRef(null), { scrollByCallback: g, scrollerRef: _, scrollToCallback: v } = un(l, d, u, n("scrollerRef"), m);
		return sn(() => (_.current = m || h.current?.ownerDocument.defaultView, () => {
			_.current = null;
		}), [_, m]), e("windowScrollTo", v), e("scrollBy", g), /* @__PURE__ */ t(u, {
			ref: h,
			"data-virtuoso-scroller": !0,
			style: {
				position: "relative",
				...o,
				...f === 0 ? void 0 : { height: f + p }
			},
			...c,
			...Y(u, s),
			children: i
		});
	});
}
var Dn = ({ children: e }) => {
	let n = a.useContext(tn), r = Z("viewportHeight"), i = Z("fixedItemHeight"), o = X("alignToBottom"), s = X("horizontalDirection"), c = W(a.useMemo(() => f(r, (e) => ze(e, s ? "width" : "height")), [r, s]), !0, X("skipAnimationFrameInResizeObserver"));
	return a.useEffect(() => {
		n && (r(n.viewportHeight), i(n.itemHeight));
	}, [
		n,
		r,
		i
	]), /* @__PURE__ */ t("div", {
		"data-viewport-type": "element",
		ref: c,
		style: bn(o),
		children: e
	});
}, On = ({ children: e }) => {
	let n = a.useContext(tn), r = Z("windowViewportRect"), i = Z("fixedItemHeight"), o = me(r, X("customScrollParent"), X("skipAnimationFrameInResizeObserver")), s = X("alignToBottom");
	return a.useEffect(() => {
		n && (i(n.itemHeight), r({
			offsetTop: 0,
			visibleHeight: n.viewportHeight,
			visibleWidth: 100
		}));
	}, [
		n,
		r,
		i
	]), /* @__PURE__ */ t("div", {
		"data-viewport-type": "window",
		ref: o,
		style: bn(s),
		children: e
	});
}, kn = ({ children: e }) => {
	let n = X("TopItemListComponent") ?? "div", r = X("headerHeight"), i = {
		...xn,
		marginTop: `${r}px`
	}, a = X("context");
	return /* @__PURE__ */ t(n, {
		style: i,
		...Y(n, a),
		children: e
	});
}, { Component: An, useEmitter: jn, useEmitterValue: X, usePublisher: Z } = /* @__PURE__ */ en(fn, {
	optional: {
		restoreStateFrom: "restoreStateFrom",
		context: "context",
		followOutput: "followOutput",
		scrollIntoViewOnChange: "scrollIntoViewOnChange",
		itemContent: "itemContent",
		groupContent: "groupContent",
		overscan: "overscan",
		increaseViewportBy: "increaseViewportBy",
		minOverscanItemCount: "minOverscanItemCount",
		totalCount: "totalCount",
		groupCounts: "groupCounts",
		topItemCount: "topItemCount",
		firstItemIndex: "firstItemIndex",
		initialTopMostItemIndex: "initialTopMostItemIndex",
		components: "components",
		atBottomThreshold: "atBottomThreshold",
		atTopThreshold: "atTopThreshold",
		computeItemKey: "computeItemKey",
		defaultItemHeight: "defaultItemHeight",
		fixedGroupHeight: "fixedGroupHeight",
		fixedItemHeight: "fixedItemHeight",
		heightEstimates: "heightEstimates",
		itemSize: "itemSize",
		scrollSeekConfiguration: "scrollSeekConfiguration",
		headerFooterTag: "HeaderFooterTag",
		data: "data",
		initialItemCount: "initialItemCount",
		initialScrollTop: "initialScrollTop",
		alignToBottom: "alignToBottom",
		useWindowScroll: "useWindowScroll",
		customScrollParent: "customScrollParent",
		scrollerRef: "scrollerRef",
		logLevel: "logLevel",
		horizontalDirection: "horizontalDirection",
		skipAnimationFrameInResizeObserver: "skipAnimationFrameInResizeObserver"
	},
	methods: {
		scrollToIndex: "scrollToIndex",
		scrollIntoView: "scrollIntoView",
		scrollTo: "scrollTo",
		scrollBy: "scrollBy",
		autoscrollToBottom: "autoscrollToBottom",
		getState: "getState"
	},
	events: {
		isScrolling: "isScrolling",
		endReached: "endReached",
		startReached: "startReached",
		rangeChanged: "rangeChanged",
		atBottomStateChange: "atBottomStateChange",
		atTopStateChange: "atTopStateChange",
		totalListHeightChanged: "totalListHeightChanged",
		itemsRendered: "itemsRendered",
		groupIndices: "groupIndices"
	}
}, /* @__PURE__ */ a.memo(function(e) {
	let r = X("useWindowScroll"), i = X("topItemsIndexes").length > 0, a = X("customScrollParent"), o = X("context");
	return /* @__PURE__ */ n(a || r ? Nn : Mn, {
		...e,
		context: o,
		children: [i && /* @__PURE__ */ t(kn, { children: /* @__PURE__ */ t(_n, { showTopList: !0 }) }), /* @__PURE__ */ n(a || r ? On : Dn, { children: [
			/* @__PURE__ */ t(Cn, {}),
			/* @__PURE__ */ t(_n, {}),
			/* @__PURE__ */ t(wn, {})
		] })]
	});
})), Mn = /* @__PURE__ */ Tn({
	useEmitter: jn,
	useEmitterValue: X,
	usePublisher: Z
}), Nn = /* @__PURE__ */ En({
	useEmitter: jn,
	useEmitterValue: X,
	usePublisher: Z
}), Pn = An, Fn = /* @__PURE__ */ z(([e, t]) => ({
	...e,
	...t
}), b(Zt, /* @__PURE__ */ z(() => {
	let e = F((e) => /* @__PURE__ */ n("td", { children: ["Item $", e] })), t = F(null), r = F((e) => /* @__PURE__ */ n("td", {
		colSpan: 1e3,
		children: ["Group ", e]
	})), i = F(null), a = F(null), o = F({}), s = F(dn), c = F(_), l = (e, t = null) => I(M(o, A((t) => t[e]), O()), t);
	return {
		components: o,
		computeItemKey: s,
		context: t,
		EmptyPlaceholder: l("EmptyPlaceholder"),
		FillerRow: l("FillerRow"),
		fixedFooterContent: a,
		fixedHeaderContent: i,
		itemContent: e,
		groupContent: r,
		ScrollerComponent: l("Scroller", "div"),
		scrollerRef: c,
		ScrollSeekPlaceholder: l("ScrollSeekPlaceholder"),
		TableBodyComponent: l("TableBody", "tbody"),
		TableComponent: l("Table", "table"),
		TableFooterComponent: l("TableFoot", "tfoot"),
		TableHeadComponent: l("TableHead", "thead"),
		TableRowComponent: l("TableRow", "tr"),
		GroupComponent: l("Group", "tr")
	};
}))), In = ({ height: e }) => /* @__PURE__ */ t("tr", { children: /* @__PURE__ */ t("td", { style: { height: e } }) }), Ln = ({ height: e }) => /* @__PURE__ */ t("tr", { children: /* @__PURE__ */ t("td", { style: {
	border: 0,
	height: e,
	padding: 0
} }) }), Rn = { overflowAnchor: "none" }, zn = {
	position: on(),
	zIndex: 2,
	overflowAnchor: "none"
}, Bn = /* @__PURE__ */ a.memo(function({ showTopList: e = !1 }) {
	let t = Q("listState"), n = Q("computeItemKey"), r = Q("firstItemIndex"), a = Q("context"), o = Q("isSeeking"), s = Q("fixedHeaderHeight"), c = Q("groupIndices").length > 0, l = Q("itemContent"), u = Q("groupContent"), d = Q("ScrollSeekPlaceholder") ?? In, f = Q("GroupComponent"), p = Q("TableRowComponent"), m = (e ? t.topItems : []).reduce((e, t, n) => (n === 0 ? e.push(t.size) : e.push(e[n - 1] + t.size), e), []);
	return (e ? t.topItems : t.items).map((t) => {
		let h = t.originalIndex, g = n(h + r, t.data, a), _ = e ? h === 0 ? 0 : m[h - 1] : 0;
		return o ? /* @__PURE__ */ i(d, {
			...Y(d, a),
			height: t.size,
			index: t.index,
			key: g,
			type: t.type || "item"
		}) : t.type === "group" ? /* @__PURE__ */ i(f, {
			...Y(f, a),
			"data-index": h,
			"data-item-index": t.index,
			"data-known-size": t.size,
			key: g,
			style: {
				...zn,
				top: s
			}
		}, u(t.index, a)) : /* @__PURE__ */ i(p, {
			...Y(p, a),
			...Sn(p, t.data),
			"data-index": h,
			"data-item-index": t.index,
			"data-known-size": t.size,
			"data-item-group-index": t.groupIndex,
			key: g,
			style: e ? {
				...zn,
				top: s + _
			} : Rn
		}, c ? l(t.index, t.groupIndex, t.data, a) : l(t.index, t.data, a));
	});
}), Vn = /* @__PURE__ */ a.memo(function() {
	let e = Q("listState"), r = Q("topItemsIndexes").length > 0, i = Kn("sizeRanges"), o = Q("useWindowScroll"), s = Q("customScrollParent"), c = Kn("windowScrollContainerState"), l = Kn("scrollContainerState"), u = s || o ? c : l, d = Q("trackItemSizes"), { callbackRef: f, ref: p } = de(i, Q("itemSize"), d, u, Q("log"), void 0, s, !1, Q("skipAnimationFrameInResizeObserver")), [m, h] = a.useState(0);
	Gn("deviation", (e) => {
		m !== e && (p.current.style.marginTop = `${e}px`, h(e));
	});
	let g = Q("EmptyPlaceholder"), _ = Q("FillerRow") ?? Ln, v = Q("TableBodyComponent"), y = Q("paddingTopAddition"), b = Q("statefulTotalCount"), x = Q("context");
	if (b === 0 && g != null) return /* @__PURE__ */ t(g, { ...Y(g, x) });
	let S = (r ? e.topItems : []).reduce((e, t) => e + t.size, 0), C = e.offsetTop + y + m - S, w = e.offsetBottom, T = C > 0 ? /* @__PURE__ */ t(_, {
		context: x,
		height: C
	}, "padding-top") : null, E = w > 0 ? /* @__PURE__ */ t(_, {
		context: x,
		height: w
	}, "padding-bottom") : null;
	return /* @__PURE__ */ n(v, {
		"data-testid": "virtuoso-item-list",
		ref: f,
		...Y(v, x),
		children: [
			T,
			r && /* @__PURE__ */ t(Bn, { showTopList: !0 }),
			/* @__PURE__ */ t(Bn, {}),
			E
		]
	});
}), Hn = ({ children: e }) => {
	let n = a.useContext(tn), r = Kn("viewportHeight"), i = Kn("fixedItemHeight"), o = W(a.useMemo(() => f(r, (e) => ze(e, "height")), [r]), !0, Q("skipAnimationFrameInResizeObserver"));
	return a.useEffect(() => {
		n && (r(n.viewportHeight), i(n.itemHeight));
	}, [
		n,
		r,
		i
	]), /* @__PURE__ */ t("div", {
		"data-viewport-type": "element",
		ref: o,
		style: bn(!1),
		children: e
	});
}, Un = ({ children: e }) => {
	let n = a.useContext(tn), r = Kn("windowViewportRect"), i = Kn("fixedItemHeight"), o = me(r, Q("customScrollParent"), Q("skipAnimationFrameInResizeObserver"));
	return a.useEffect(() => {
		n && (i(n.itemHeight), r({
			offsetTop: 0,
			visibleHeight: n.viewportHeight,
			visibleWidth: 100
		}));
	}, [
		n,
		r,
		i
	]), /* @__PURE__ */ t("div", {
		"data-viewport-type": "window",
		ref: o,
		style: bn(!1),
		children: e
	});
}, { Component: Wn, useEmitter: Gn, useEmitterValue: Q, usePublisher: Kn } = /* @__PURE__ */ en(Fn, {
	optional: {
		restoreStateFrom: "restoreStateFrom",
		context: "context",
		followOutput: "followOutput",
		firstItemIndex: "firstItemIndex",
		itemContent: "itemContent",
		groupContent: "groupContent",
		fixedHeaderContent: "fixedHeaderContent",
		fixedFooterContent: "fixedFooterContent",
		overscan: "overscan",
		increaseViewportBy: "increaseViewportBy",
		minOverscanItemCount: "minOverscanItemCount",
		totalCount: "totalCount",
		topItemCount: "topItemCount",
		initialTopMostItemIndex: "initialTopMostItemIndex",
		components: "components",
		groupCounts: "groupCounts",
		atBottomThreshold: "atBottomThreshold",
		atTopThreshold: "atTopThreshold",
		computeItemKey: "computeItemKey",
		defaultItemHeight: "defaultItemHeight",
		fixedGroupHeight: "fixedGroupHeight",
		fixedItemHeight: "fixedItemHeight",
		itemSize: "itemSize",
		scrollSeekConfiguration: "scrollSeekConfiguration",
		data: "data",
		initialItemCount: "initialItemCount",
		initialScrollTop: "initialScrollTop",
		alignToBottom: "alignToBottom",
		useWindowScroll: "useWindowScroll",
		customScrollParent: "customScrollParent",
		scrollerRef: "scrollerRef",
		logLevel: "logLevel"
	},
	methods: {
		scrollToIndex: "scrollToIndex",
		scrollIntoView: "scrollIntoView",
		scrollTo: "scrollTo",
		scrollBy: "scrollBy",
		getState: "getState"
	},
	events: {
		isScrolling: "isScrolling",
		endReached: "endReached",
		startReached: "startReached",
		rangeChanged: "rangeChanged",
		atBottomStateChange: "atBottomStateChange",
		atTopStateChange: "atTopStateChange",
		totalListHeightChanged: "totalListHeightChanged",
		itemsRendered: "itemsRendered",
		groupIndices: "groupIndices"
	}
}, /* @__PURE__ */ a.memo(function(e) {
	let r = Q("useWindowScroll"), i = Q("customScrollParent"), o = Kn("fixedHeaderHeight"), s = Kn("fixedFooterHeight"), c = Q("fixedHeaderContent"), l = Q("fixedFooterContent"), u = Q("context"), d = W(a.useMemo(() => f(o, (e) => ze(e, "height")), [o]), !0, Q("skipAnimationFrameInResizeObserver")), p = W(a.useMemo(() => f(s, (e) => ze(e, "height")), [s]), !0, Q("skipAnimationFrameInResizeObserver")), m = i || r ? Jn : qn, h = i || r ? Un : Hn, g = Q("TableComponent"), _ = Q("TableHeadComponent"), v = Q("TableFooterComponent"), y = c ? /* @__PURE__ */ t(_, {
		ref: d,
		style: {
			position: "sticky",
			top: 0,
			zIndex: 2
		},
		...Y(_, u),
		children: c()
	}, "TableHead") : null, b = l ? /* @__PURE__ */ t(v, {
		ref: p,
		style: {
			bottom: 0,
			position: "sticky",
			zIndex: 1
		},
		...Y(v, u),
		children: l()
	}, "TableFoot") : null;
	return /* @__PURE__ */ t(m, {
		...e,
		...Y(m, u),
		children: /* @__PURE__ */ t(h, { children: /* @__PURE__ */ n(g, {
			style: {
				borderSpacing: 0,
				overflowAnchor: "none"
			},
			...Y(g, u),
			children: [
				y,
				/* @__PURE__ */ t(Vn, {}, "TableBody"),
				b
			]
		}) })
	});
})), qn = /* @__PURE__ */ Tn({
	useEmitter: Gn,
	useEmitterValue: Q,
	usePublisher: Kn
}), Jn = /* @__PURE__ */ En({
	useEmitter: Gn,
	useEmitterValue: Q,
	usePublisher: Kn
}), Yn = {
	bottom: 0,
	itemHeight: 0,
	items: [],
	itemWidth: 0,
	offsetBottom: 0,
	offsetTop: 0,
	top: 0
}, Xn = {
	bottom: 0,
	itemHeight: 0,
	items: [{ index: 0 }],
	itemWidth: 0,
	offsetBottom: 0,
	offsetTop: 0,
	top: 0
}, { ceil: Zn, floor: Qn, max: $n, min: er, round: tr } = Math;
function nr(e, t, n) {
	return Array.from({ length: t - e + 1 }).map((t, r) => ({
		data: n === null ? null : n[r + e],
		index: r + e
	}));
}
function rr(e) {
	return {
		...Xn,
		items: e
	};
}
function ir(e, t) {
	return e !== void 0 && e.width === t.width && e.height === t.height;
}
function ar(e, t) {
	return e !== void 0 && e.column === t.column && e.row === t.row;
}
var or = /* @__PURE__ */ z(([{ increaseViewportBy: e, listBoundary: t, overscan: n, visibleRange: r }, { footerHeight: i, headerHeight: a, scrollBy: o, scrollContainerState: s, scrollTo: c, scrollTop: l, smoothScrollTargetReached: u, viewportHeight: d }, f, p, { didMount: m, propsReady: h }, { customScrollParent: g, useWindowScroll: _, windowScrollContainerState: v, windowScrollTo: y, windowViewportRect: b }, C]) => {
	let w = F(0), ee = F(0), D = F(Yn), N = F({
		height: 0,
		width: 0
	}), re = F({
		height: 0,
		width: 0
	}), ie = L(), z = L(), ae = F(0), oe = F(null), se = F({
		column: 0,
		row: 0
	}), H = L(), ce = L(), le = F(!1), U = F(0), W = F(!0), ue = F(!1), de = F(!1);
	x(M(m, P(U), k(([e, t]) => t !== 0)), () => {
		S(W, !1);
	}), x(M(B(m, W, re, N, U, ue), k(([e, t, n, r, , i]) => e && !t && n.height !== 0 && r.height !== 0 && !i)), ([, , , , e]) => {
		S(ue, !0), dt(1, () => {
			S(ie, e);
		}), E(M(l), () => {
			S(t, [0, 0]), S(W, !0);
		});
	}), T(M(ce, k((e) => e != null && e.scrollTop > 0), j(0)), ee), x(M(m, P(ce), k(([, e]) => e != null)), ([, e]) => {
		e && (S(N, e.viewport), S(re, e.item), S(se, e.gap), e.scrollTop > 0 && (S(le, !0), E(M(l, te(1)), (e) => {
			S(le, !1);
		}), S(c, { top: e.scrollTop })));
	}), T(M(N, A(({ height: e }) => e)), d), T(M(B(V(N, ir), V(re, ir), V(se, (e, t) => e !== void 0 && e.column === t.column && e.row === t.row), V(l)), A(([e, t, n, r]) => ({
		gap: n,
		item: t,
		scrollTop: r,
		viewport: e
	}))), H), T(M(B(V(w), r, V(se, ar), V(re, ir), V(N, ir), V(oe), V(ee), V(le), V(W), V(U)), k(([, , , , , , , e]) => !e), A(([e, [t, n], r, i, a, o, s, , c, l]) => {
		let { column: u, row: d } = r, { height: f, width: p } = i, { width: m } = a;
		if (s === 0 && (e === 0 || m === 0)) return Yn;
		if (p === 0) {
			let t = ft(l, e);
			return rr(nr(t, t + Math.max(s - 1, 0), o));
		}
		let h = sr(m, p, u), g, _;
		c ? t === 0 && n === 0 && s > 0 ? (g = 0, _ = s - 1) : (g = h * Qn((t + d) / (f + d)), _ = h * Zn((n + d) / (f + d)) - 1, _ = er(e - 1, $n(_, h - 1)), g = er(_, $n(0, g))) : (g = 0, _ = -1);
		let v = nr(g, _, o), { bottom: y, top: b } = cr(a, r, i, v), x = Zn(e / h);
		return {
			bottom: y,
			itemHeight: f,
			items: v,
			itemWidth: p,
			offsetBottom: x * f + (x - 1) * d - y,
			offsetTop: b,
			top: b
		};
	})), D), T(M(oe, k((e) => e !== null), A((e) => e.length)), w), T(M(B(N, re, D, se), k(([e, t, { items: n }]) => n.length > 0 && t.height !== 0 && e.height !== 0), A(([e, t, { items: n }, r]) => {
		let { bottom: i, top: a } = cr(e, r, t, n);
		return [a, i];
	}), O(Pe)), t);
	let fe = F(!1);
	T(M(l, P(fe), A(([e, t]) => t || e !== 0)), fe);
	let pe = R(M(B(D, w), k(([{ items: e }]) => e.length > 0), P(fe), k(([[e, t], n]) => {
		let r = e.items[e.items.length - 1].index === t - 1;
		return (n || e.bottom > 0 && e.itemHeight > 0 && e.offsetBottom === 0 && e.items.length === t) && r;
	}), A(([[, e]]) => e - 1), O())), me = R(M(V(D), k(({ items: e }) => e.length > 0 && e[0].index === 0), j(0), O())), G = R(M(V(D), P(le), k(([{ items: e }, t]) => e.length > 0 && !t), A(([{ items: e }]) => ({
		endIndex: e[e.length - 1].index,
		startIndex: e[0].index
	})), O(Ne), ne(0)));
	T(G, p.scrollSeekRangeChanged), T(M(ie, P(N, re, w, se), A(([e, t, n, r, i]) => {
		let a = ct(e), { align: o, behavior: s, offset: c } = a, l = a.index;
		l === "LAST" && (l = r - 1), l = $n(0, l, er(r - 1, l));
		let u = lr(t, i, n, l);
		return o === "end" ? u = tr(u - t.height + n.height) : o === "center" && (u = tr(u - t.height / 2 + n.height / 2)), c !== void 0 && c !== 0 && (u += c), {
			behavior: s,
			top: u
		};
	})), c);
	let he = I(M(D, A((e) => e.offsetBottom + e.bottom)), 0);
	return T(M(b, A((e) => ({
		height: e.visibleHeight,
		width: e.visibleWidth
	}))), N), {
		customScrollParent: g,
		data: oe,
		deviation: ae,
		footerHeight: i,
		gap: se,
		headerHeight: a,
		increaseViewportBy: e,
		initialItemCount: ee,
		itemDimensions: re,
		overscan: n,
		restoreStateFrom: ce,
		scrollBy: o,
		scrollContainerState: s,
		scrollHeight: z,
		scrollTo: c,
		scrollToIndex: ie,
		scrollTop: l,
		smoothScrollTargetReached: u,
		totalCount: w,
		useWindowScroll: _,
		viewportDimensions: N,
		windowScrollContainerState: v,
		windowScrollTo: y,
		windowViewportRect: b,
		...p,
		gridState: D,
		horizontalDirection: de,
		initialTopMostItemIndex: U,
		totalListHeight: he,
		...f,
		endReached: pe,
		propsReady: h,
		rangeChanged: G,
		startReached: me,
		stateChanged: H,
		stateRestoreInProgress: le,
		...C
	};
}, b(Et, G, bt, Wt, ot, Gt, U));
function sr(e, t, n) {
	return $n(1, Qn((e + n) / (Qn(t) + n)));
}
function cr(e, t, n, r) {
	let { height: i } = n;
	if (i === void 0 || r.length === 0) return {
		bottom: 0,
		top: 0
	};
	let a = lr(e, t, n, r[0].index);
	return {
		bottom: lr(e, t, n, r[r.length - 1].index) + i,
		top: a
	};
}
function lr(e, t, n, r) {
	let i = Qn(r / sr(e.width, n.width, t.column)), a = i * n.height + $n(0, i - 1) * t.row;
	return a > 0 ? a + t.row : a;
}
var ur = /* @__PURE__ */ z(([e, t]) => ({
	...e,
	...t
}), b(or, /* @__PURE__ */ z(() => {
	let e = F((e) => `Item ${e}`), t = F({}), n = F(null), r = F("virtuoso-grid-item"), i = F("virtuoso-grid-list"), a = F(dn), o = F("div"), s = F(_), c = (e, n = null) => I(M(t, A((t) => t[e]), O()), n), l = F(!1), u = F(!1);
	return T(V(u), l), {
		components: t,
		computeItemKey: a,
		context: n,
		FooterComponent: c("Footer"),
		HeaderComponent: c("Header"),
		headerFooterTag: o,
		itemClassName: r,
		ItemComponent: c("Item", "div"),
		itemContent: e,
		listClassName: i,
		ListComponent: c("List", "div"),
		readyStateChanged: l,
		reportReadyState: u,
		ScrollerComponent: c("Scroller", "div"),
		scrollerRef: s,
		ScrollSeekPlaceholder: c("ScrollSeekPlaceholder", "div")
	};
}))), dr = /* @__PURE__ */ a.memo(function() {
	let e = $("gridState"), n = $("listClassName"), r = $("itemClassName"), o = $("itemContent"), s = $("computeItemKey"), c = $("isSeeking"), l = vr("scrollHeight"), u = $("ItemComponent"), d = $("ListComponent"), f = $("ScrollSeekPlaceholder"), p = $("context"), m = vr("itemDimensions"), h = vr("gap"), g = $("log"), _ = $("stateRestoreInProgress"), v = vr("reportReadyState"), y = W(a.useMemo(() => (e) => {
		let t = e.parentElement.parentElement.scrollHeight;
		l(t);
		let n = e.firstChild;
		if (n !== null) {
			let { height: e, width: t } = n.getBoundingClientRect();
			m({
				height: e,
				width: t
			});
		}
		h({
			column: xr("column-gap", getComputedStyle(e).columnGap, g),
			row: xr("row-gap", getComputedStyle(e).rowGap, g)
		});
	}, [
		l,
		m,
		h,
		g
	]), !0, !1);
	return sn(() => {
		e.itemHeight > 0 && e.itemWidth > 0 && v(!0);
	}, [e]), _ ? null : /* @__PURE__ */ t(d, {
		className: n,
		ref: y,
		...Y(d, p),
		"data-testid": "virtuoso-item-list",
		style: {
			paddingBottom: e.offsetBottom,
			paddingTop: e.offsetTop
		},
		children: e.items.map((n) => {
			let a = s(n.index, n.data, p);
			return c ? /* @__PURE__ */ t(f, {
				...Y(f, p),
				height: e.itemHeight,
				index: n.index,
				width: e.itemWidth
			}, a) : /* @__PURE__ */ i(u, {
				...Y(u, p),
				className: r,
				"data-index": n.index,
				key: a
			}, o(n.index, n.data, p));
		})
	});
}), fr = a.memo(function() {
	let e = $("HeaderComponent"), n = vr("headerHeight"), r = $("headerFooterTag"), i = W(a.useMemo(() => (e) => {
		n(ze(e, "height"));
	}, [n]), !0, !1), o = $("context");
	return e == null ? null : /* @__PURE__ */ t(r, {
		ref: i,
		children: /* @__PURE__ */ t(e, { ...Y(e, o) })
	});
}), pr = a.memo(function() {
	let e = $("FooterComponent"), n = vr("footerHeight"), r = $("headerFooterTag"), i = W(a.useMemo(() => (e) => {
		n(ze(e, "height"));
	}, [n]), !0, !1), o = $("context");
	return e == null ? null : /* @__PURE__ */ t(r, {
		ref: i,
		children: /* @__PURE__ */ t(e, { ...Y(e, o) })
	});
}), mr = ({ children: e }) => {
	let n = a.useContext(nn), r = vr("itemDimensions"), i = vr("viewportDimensions"), o = W(a.useMemo(() => (e) => {
		i(e.getBoundingClientRect());
	}, [i]), !0, !1);
	return a.useEffect(() => {
		n && (i({
			height: n.viewportHeight,
			width: n.viewportWidth
		}), r({
			height: n.itemHeight,
			width: n.itemWidth
		}));
	}, [
		n,
		i,
		r
	]), /* @__PURE__ */ t("div", {
		ref: o,
		style: bn(!1),
		children: e
	});
}, hr = ({ children: e }) => {
	let n = a.useContext(nn), r = vr("windowViewportRect"), i = vr("itemDimensions"), o = me(r, $("customScrollParent"), !1);
	return a.useEffect(() => {
		n && (i({
			height: n.itemHeight,
			width: n.itemWidth
		}), r({
			offsetTop: 0,
			visibleHeight: n.viewportHeight,
			visibleWidth: n.viewportWidth
		}));
	}, [
		n,
		r,
		i
	]), /* @__PURE__ */ t("div", {
		ref: o,
		style: bn(!1),
		children: e
	});
}, { Component: gr, useEmitter: _r, useEmitterValue: $, usePublisher: vr } = /* @__PURE__ */ en(ur, {
	optional: {
		context: "context",
		totalCount: "totalCount",
		overscan: "overscan",
		itemContent: "itemContent",
		components: "components",
		computeItemKey: "computeItemKey",
		data: "data",
		initialItemCount: "initialItemCount",
		scrollSeekConfiguration: "scrollSeekConfiguration",
		headerFooterTag: "headerFooterTag",
		listClassName: "listClassName",
		itemClassName: "itemClassName",
		useWindowScroll: "useWindowScroll",
		customScrollParent: "customScrollParent",
		scrollerRef: "scrollerRef",
		logLevel: "logLevel",
		restoreStateFrom: "restoreStateFrom",
		initialTopMostItemIndex: "initialTopMostItemIndex",
		increaseViewportBy: "increaseViewportBy"
	},
	methods: {
		scrollTo: "scrollTo",
		scrollBy: "scrollBy",
		scrollToIndex: "scrollToIndex"
	},
	events: {
		isScrolling: "isScrolling",
		endReached: "endReached",
		startReached: "startReached",
		rangeChanged: "rangeChanged",
		atBottomStateChange: "atBottomStateChange",
		atTopStateChange: "atTopStateChange",
		stateChanged: "stateChanged",
		readyStateChanged: "readyStateChanged"
	}
}, /* @__PURE__ */ a.memo(function({ ...e }) {
	let r = $("useWindowScroll"), i = $("customScrollParent"), a = i || r ? br : yr, o = i || r ? hr : mr, s = $("context");
	return /* @__PURE__ */ t(a, {
		...e,
		...Y(a, s),
		children: /* @__PURE__ */ n(o, { children: [
			/* @__PURE__ */ t(fr, {}),
			/* @__PURE__ */ t(dr, {}),
			/* @__PURE__ */ t(pr, {})
		] })
	});
})), yr = /* @__PURE__ */ Tn({
	useEmitter: _r,
	useEmitterValue: $,
	usePublisher: vr
}), br = /* @__PURE__ */ En({
	useEmitter: _r,
	useEmitterValue: $,
	usePublisher: vr
});
function xr(e, t, n) {
	return t !== "normal" && t?.endsWith("px") !== !0 && n(`${e} was not resolved to pixel value correctly`, t, H.WARN), t === "normal" ? 0 : parseInt(t ?? "0", 10);
}
//#endregion
export { Pn as t };
