//#region node_modules/es-toolkit/dist/compat/predicate/isArray.mjs
function e(e) {
	return Array.isArray(e);
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/predicate/isPlainObject.mjs
function t(e) {
	if (typeof e != "object" || !e) return !1;
	if (Object.getPrototypeOf(e) === null) return !0;
	if (Object.prototype.toString.call(e) !== "[object Object]") {
		let t = e[Symbol.toStringTag];
		return t == null || !Object.getOwnPropertyDescriptor(e, Symbol.toStringTag)?.writable ? !1 : e.toString() === `[object ${t}]`;
	}
	let t = e;
	for (; Object.getPrototypeOf(t) !== null;) t = Object.getPrototypeOf(t);
	return Object.getPrototypeOf(e) === t;
}
//#endregion
//#region node_modules/es-toolkit/dist/function/noop.mjs
function n() {}
//#endregion
//#region node_modules/es-toolkit/dist/compat/_internal/getSymbols.mjs
function r(e) {
	return Object.getOwnPropertySymbols(e).filter((t) => Object.prototype.propertyIsEnumerable.call(e, t));
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/_internal/getTag.mjs
function i(e) {
	return e == null ? e === void 0 ? "[object Undefined]" : "[object Null]" : Object.prototype.toString.call(e);
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/_internal/tags.mjs
var a = "[object RegExp]", o = "[object String]", s = "[object Number]", c = "[object Boolean]", l = "[object Arguments]", u = "[object Symbol]", d = "[object Date]", f = "[object Map]", p = "[object Set]", m = "[object Array]", h = "[object ArrayBuffer]", g = "[object Object]", _ = "[object DataView]", v = "[object Uint8Array]", y = "[object Uint8ClampedArray]", b = "[object Uint16Array]", x = "[object Uint32Array]", S = "[object Int8Array]", C = "[object Int16Array]", w = "[object Int32Array]", T = "[object Float32Array]", E = "[object Float64Array]", D = typeof globalThis == "object" && globalThis || typeof window == "object" && window || typeof self == "object" && self || typeof global == "object" && global || (function() {
	return this;
})();
//#endregion
//#region node_modules/es-toolkit/dist/predicate/isBuffer.mjs
function O(e) {
	return D.Buffer !== void 0 && D.Buffer.isBuffer(e);
}
//#endregion
//#region node_modules/es-toolkit/dist/predicate/isLength.mjs
function k(e) {
	return Number.isSafeInteger(e) && e >= 0;
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/predicate/isArrayLike.mjs
function A(e) {
	return e != null && typeof e != "function" && k(e.length);
}
//#endregion
//#region node_modules/es-toolkit/dist/_internal/isUnsafeProperty.mjs
function ee(e) {
	return e === "__proto__";
}
//#endregion
//#region node_modules/es-toolkit/dist/predicate/isPrimitive.mjs
function j(e) {
	return e == null || typeof e != "object" && typeof e != "function";
}
//#endregion
//#region node_modules/es-toolkit/dist/predicate/isTypedArray.mjs
function M(e) {
	return ArrayBuffer.isView(e) && !(e instanceof DataView);
}
//#endregion
//#region node_modules/es-toolkit/dist/object/cloneDeepWith.mjs
function N(e, t) {
	return P(e, void 0, e, /* @__PURE__ */ new Map(), t);
}
function P(e, t, n, r = /* @__PURE__ */ new Map(), i = void 0) {
	let a = i?.(e, t, n, r);
	if (a !== void 0) return a;
	if (j(e)) return e;
	if (r.has(e)) return r.get(e);
	if (Array.isArray(e)) {
		let t = Array(e.length);
		r.set(e, t);
		for (let a = 0; a < e.length; a++) t[a] = P(e[a], a, n, r, i);
		return Object.hasOwn(e, "index") && (t.index = e.index), Object.hasOwn(e, "input") && (t.input = e.input), t;
	}
	if (e instanceof Date) return new Date(e.getTime());
	if (e instanceof RegExp) {
		let t = new RegExp(e.source, e.flags);
		return t.lastIndex = e.lastIndex, t;
	}
	if (e instanceof Map) {
		let t = /* @__PURE__ */ new Map();
		r.set(e, t);
		for (let [a, o] of e) t.set(a, P(o, a, n, r, i));
		return t;
	}
	if (e instanceof Set) {
		let t = /* @__PURE__ */ new Set();
		r.set(e, t);
		for (let a of e) t.add(P(a, void 0, n, r, i));
		return t;
	}
	if (O(e)) return e.subarray();
	if (M(e)) {
		let t = new (Object.getPrototypeOf(e)).constructor(e.length);
		r.set(e, t);
		for (let a = 0; a < e.length; a++) t[a] = P(e[a], a, n, r, i);
		return t;
	}
	if (e instanceof ArrayBuffer || typeof SharedArrayBuffer < "u" && e instanceof SharedArrayBuffer) return e.slice(0);
	if (e instanceof DataView) {
		let t = new DataView(e.buffer.slice(0), e.byteOffset, e.byteLength);
		return r.set(e, t), F(t, e, n, r, i), t;
	}
	if (typeof File < "u" && e instanceof File) {
		let t = new File([e], e.name, { type: e.type });
		return r.set(e, t), F(t, e, n, r, i), t;
	}
	if (typeof Blob < "u" && e instanceof Blob) {
		let t = new Blob([e], { type: e.type });
		return r.set(e, t), F(t, e, n, r, i), t;
	}
	if (e instanceof Error) {
		let t = structuredClone(e);
		return r.set(e, t), t.message = e.message, t.name = e.name, t.stack = e.stack, t.cause = e.cause, t.constructor = e.constructor, F(t, e, n, r, i), t;
	}
	if (e instanceof Boolean) {
		let t = new Boolean(e.valueOf());
		return r.set(e, t), F(t, e, n, r, i), t;
	}
	if (e instanceof Number) {
		let t = new Number(e.valueOf());
		return r.set(e, t), F(t, e, n, r, i), t;
	}
	if (e instanceof String) {
		let t = new String(e.valueOf());
		return r.set(e, t), F(t, e, n, r, i), t;
	}
	if (typeof e == "object" && I(e)) {
		let t = Object.create(Object.getPrototypeOf(e));
		return r.set(e, t), F(t, e, n, r, i), t;
	}
	return e;
}
function F(e, t, n = e, i, a) {
	let o = [...Object.keys(t), ...r(t)];
	for (let r = 0; r < o.length; r++) {
		let s = o[r], c = Object.getOwnPropertyDescriptor(e, s);
		(c == null || c.writable) && (e[s] = P(t[s], s, n, i, a));
	}
}
function I(e) {
	switch (i(e)) {
		case l:
		case m:
		case h:
		case _:
		case c:
		case d:
		case T:
		case E:
		case S:
		case C:
		case w:
		case f:
		case s:
		case g:
		case a:
		case p:
		case o:
		case u:
		case v:
		case y:
		case b:
		case x: return !0;
		default: return !1;
	}
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/object/cloneDeepWith.mjs
function L(e, t) {
	return N(e, (n, r, a, u) => {
		let d = t?.(n, r, a, u);
		if (d !== void 0) return d;
		if (typeof e == "object") {
			if (i(e) === "[object Object]" && typeof e.constructor != "function") {
				let t = {};
				return u.set(e, t), F(t, e, a, u), t;
			}
			switch (Object.prototype.toString.call(e)) {
				case s:
				case o:
				case c: {
					let t = new e.constructor(e?.valueOf());
					return F(t, e), t;
				}
				case l: {
					let t = {};
					return F(t, e), t.length = e.length, t[Symbol.iterator] = e[Symbol.iterator], t;
				}
				default: return;
			}
		}
	});
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/object/cloneDeep.mjs
function R(e) {
	return L(e);
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/predicate/isArguments.mjs
function z(e) {
	return typeof e == "object" && !!e && i(e) === "[object Arguments]";
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/predicate/isObjectLike.mjs
function B(e) {
	return typeof e == "object" && !!e;
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/predicate/isArrayLikeObject.mjs
function V(e) {
	return B(e) && A(e);
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/predicate/isTypedArray.mjs
function H(e) {
	return M(e);
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/_internal/isPrototype.mjs
function U(e) {
	let t = e?.constructor;
	return e === (typeof t == "function" ? t.prototype : Object.prototype);
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/function/memoize.mjs
function W(e, t) {
	if (typeof e != "function" || t != null && typeof t != "function") throw TypeError("Expected a function");
	let n = function(...r) {
		let i = t ? t.apply(this, r) : r[0], a = n.cache;
		if (a.has(i)) return a.get(i);
		let o = e.apply(this, r);
		return n.cache = a.set(i, o) || a, o;
	};
	return n.cache = new (W.Cache || Map)(), n;
}
W.Cache = Map;
//#endregion
//#region node_modules/es-toolkit/dist/compat/object/clone.mjs
function G(t) {
	if (j(t)) return t;
	let n = i(t);
	if (!K(t)) return {};
	if (e(t)) {
		let e = Array.from(t);
		return t.length > 0 && typeof t[0] == "string" && Object.hasOwn(t, "index") && (e.index = t.index, e.input = t.input), e;
	}
	if (H(t)) {
		let e = t, n = e.constructor;
		return new n(e.buffer, e.byteOffset, e.length);
	}
	if (n === "[object ArrayBuffer]") return new ArrayBuffer(t.byteLength);
	if (n === "[object DataView]") {
		let e = t, n = e.buffer, r = e.byteOffset, i = e.byteLength, a = new ArrayBuffer(i), o = new Uint8Array(n, r, i);
		return new Uint8Array(a).set(o), new DataView(a);
	}
	if (n === "[object Boolean]" || n === "[object Number]" || n === "[object String]") {
		let e = t.constructor, r = new e(t.valueOf());
		return n === "[object String]" ? Y(r, t) : q(r, t), r;
	}
	if (n === "[object Date]") return new Date(Number(t));
	if (n === "[object RegExp]") {
		let e = t, n = new RegExp(e.source, e.flags);
		return n.lastIndex = e.lastIndex, n;
	}
	if (n === "[object Symbol]") return Object(Symbol.prototype.valueOf.call(t));
	if (n === "[object Map]") {
		let e = t, n = /* @__PURE__ */ new Map();
		return e.forEach((e, t) => {
			n.set(t, e);
		}), n;
	}
	if (n === "[object Set]") {
		let e = t, n = /* @__PURE__ */ new Set();
		return e.forEach((e) => {
			n.add(e);
		}), n;
	}
	if (n === "[object Arguments]") {
		let e = t, n = {};
		return q(n, e), n.length = e.length, n[Symbol.iterator] = e[Symbol.iterator], n;
	}
	let r = {};
	return X(r, t), q(r, t), J(r, t), r;
}
function K(e) {
	switch (i(e)) {
		case l:
		case m:
		case h:
		case _:
		case c:
		case d:
		case T:
		case E:
		case S:
		case C:
		case w:
		case f:
		case s:
		case g:
		case a:
		case p:
		case o:
		case u:
		case v:
		case y:
		case b:
		case x: return !0;
		default: return !1;
	}
}
function q(e, t) {
	for (let n in t) Object.hasOwn(t, n) && (e[n] = t[n]);
}
function J(e, t) {
	let n = Object.getOwnPropertySymbols(t);
	for (let r = 0; r < n.length; r++) {
		let i = n[r];
		Object.prototype.propertyIsEnumerable.call(t, i) && (e[i] = t[i]);
	}
}
function Y(e, t) {
	let n = t.valueOf().length;
	for (let r in t) Object.hasOwn(t, r) && (Number.isNaN(Number(r)) || Number(r) >= n) && (e[r] = t[r]);
}
function X(e, t) {
	let n = Object.getPrototypeOf(t);
	n !== null && typeof t.constructor == "function" && Object.setPrototypeOf(e, n);
}
//#endregion
//#region node_modules/es-toolkit/dist/object/clone.mjs
function Z(e) {
	if (j(e)) return e;
	if (Array.isArray(e) || M(e) || e instanceof ArrayBuffer || typeof SharedArrayBuffer < "u" && e instanceof SharedArrayBuffer) return e.slice(0);
	let t = Object.getPrototypeOf(e);
	if (t == null) return Object.assign(Object.create(t), e);
	let n = t.constructor;
	if (e instanceof Date || e instanceof Map || e instanceof Set) return new n(e);
	if (e instanceof RegExp) {
		let t = new n(e);
		return t.lastIndex = e.lastIndex, t;
	}
	if (e instanceof DataView) return new n(e.buffer.slice(0));
	if (e instanceof Error) {
		let t;
		return t = e instanceof AggregateError ? new n(e.errors, e.message, { cause: e.cause }) : new n(e.message, { cause: e.cause }), t.stack = e.stack, Object.assign(t, e), t;
	}
	return typeof File < "u" && e instanceof File ? new n([e], e.name, {
		type: e.type,
		lastModified: e.lastModified
	}) : typeof e == "object" ? Object.assign(Object.create(t), e) : e;
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/object/mergeWith.mjs
function Q(e, ...t) {
	let n = t.slice(0, -1), r = t[t.length - 1], i = e;
	for (let e = 0; e < n.length; e++) {
		let t = n[e];
		i = $(i, t, r, /* @__PURE__ */ new Map());
	}
	return i;
}
function $(e, n, i, a) {
	if (j(e) && (e = Object(e)), typeof n != "object" || !n) return e;
	if (a.has(n)) return Z(a.get(n));
	if (a.set(n, e), Array.isArray(n)) {
		n = n.slice();
		for (let e = 0; e < n.length; e++) n[e] = n[e] ?? void 0;
	}
	let o = [...Object.keys(n), ...r(n)];
	for (let r = 0; r < o.length; r++) {
		let s = o[r];
		if (ee(s)) continue;
		let c = n[s], l = e[s];
		if (z(c) && (c = { ...c }), z(l) && (l = { ...l }), O(c) && (c = R(c)), Array.isArray(c)) {
			if (Array.isArray(l)) {
				let e = [], t = Reflect.ownKeys(l);
				for (let n = 0; n < t.length; n++) {
					let r = t[n];
					e[r] = l[r];
				}
				l = e;
			} else if (V(l)) {
				let e = [];
				for (let t = 0; t < l.length; t++) e[t] = l[t];
				l = e;
			} else l = [];
		}
		let u = i(l, c, s, e, n, a);
		u === void 0 ? Array.isArray(c) || B(l) && B(c) && (t(l) || t(c) || H(l) || H(c)) ? e[s] = $(l, c, i, a) : l == null && t(c) ? e[s] = $({}, c, i, a) : l == null && H(c) ? e[s] = R(c) : (l === void 0 || c !== void 0) && (e[s] = c) : e[s] = u;
	}
	return e;
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/object/merge.mjs
function te(e, ...t) {
	return Q(e, ...t, n);
}
//#endregion
//#region node_modules/es-toolkit/dist/compat/predicate/isEmpty.mjs
function ne(e) {
	if (e == null) return !0;
	if (A(e)) return typeof e.splice != "function" && typeof e != "string" && !O(e) && !H(e) && !z(e) ? !1 : e.length === 0;
	if (typeof e == "object" || typeof e == "function") {
		if (e instanceof Map || e instanceof Set) return e.size === 0;
		let t = Object.keys(e);
		return U(e) ? t.filter((e) => e !== "constructor").length === 0 : t.length === 0;
	}
	return !0;
}
//#endregion
export { W as i, te as n, G as r, ne as t };
