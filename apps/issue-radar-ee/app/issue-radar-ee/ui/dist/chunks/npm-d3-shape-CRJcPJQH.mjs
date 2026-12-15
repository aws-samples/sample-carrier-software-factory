import { t as e } from "./npm-d3-path-DO9I5u9f.mjs";
//#region node_modules/d3-shape/src/constant.js
function t(e) {
	return function() {
		return e;
	};
}
//#endregion
//#region node_modules/d3-shape/src/math.js
var n = Math.abs, r = Math.atan2, i = Math.cos, a = Math.max, o = Math.min, s = Math.sin, c = Math.sqrt, l = Math.PI, u = l / 2, d = 2 * l;
function f(e) {
	return e > 1 ? 0 : e < -1 ? l : Math.acos(e);
}
function p(e) {
	return e >= 1 ? u : e <= -1 ? -u : Math.asin(e);
}
//#endregion
//#region node_modules/d3-shape/src/path.js
function m(t) {
	let n = 3;
	return t.digits = function(e) {
		if (!arguments.length) return n;
		if (e == null) n = null;
		else {
			let t = Math.floor(e);
			if (!(t >= 0)) throw RangeError(`invalid digits: ${e}`);
			n = t;
		}
		return t;
	}, () => new e(n);
}
//#endregion
//#region node_modules/d3-shape/src/arc.js
function h(e) {
	return e.innerRadius;
}
function g(e) {
	return e.outerRadius;
}
function _(e) {
	return e.startAngle;
}
function v(e) {
	return e.endAngle;
}
function y(e) {
	return e && e.padAngle;
}
function b(e, t, n, r, i, a, o, s) {
	var c = n - e, l = r - t, u = o - i, d = s - a, f = d * c - u * l;
	if (!(f * f < 1e-12)) return f = (u * (t - a) - d * (e - i)) / f, [e + f * c, t + f * l];
}
function x(e, t, n, r, i, o, s) {
	var l = e - n, u = t - r, d = (s ? o : -o) / c(l * l + u * u), f = d * u, p = -d * l, m = e + f, h = t + p, g = n + f, _ = r + p, v = (m + g) / 2, y = (h + _) / 2, b = g - m, x = _ - h, S = b * b + x * x, C = i - o, w = m * _ - g * h, T = (x < 0 ? -1 : 1) * c(a(0, C * C * S - w * w)), E = (w * x - b * T) / S, D = (-w * b - x * T) / S, ee = (w * x + b * T) / S, O = (-w * b + x * T) / S, k = E - v, A = D - y, j = ee - v, M = O - y;
	return k * k + A * A > j * j + M * M && (E = ee, D = O), {
		cx: E,
		cy: D,
		x01: -f,
		y01: -p,
		x11: E * (i / C - 1),
		y11: D * (i / C - 1)
	};
}
function S() {
	var e = h, a = g, S = t(0), C = null, w = _, T = v, E = y, D = null, ee = m(O);
	function O() {
		var t, m, h = +e.apply(this, arguments), g = +a.apply(this, arguments), _ = w.apply(this, arguments) - u, v = T.apply(this, arguments) - u, y = n(v - _), O = v > _;
		if (D ||= t = ee(), g < h && (m = g, g = h, h = m), !(g > 1e-12)) D.moveTo(0, 0);
		else if (y > d - 1e-12) D.moveTo(g * i(_), g * s(_)), D.arc(0, 0, g, _, v, !O), h > 1e-12 && (D.moveTo(h * i(v), h * s(v)), D.arc(0, 0, h, v, _, O));
		else {
			var k = _, A = v, j = _, M = v, te = y, N = y, P = E.apply(this, arguments) / 2, F = P > 1e-12 && (C ? +C.apply(this, arguments) : c(h * h + g * g)), I = o(n(g - h) / 2, +S.apply(this, arguments)), L = I, R = I, z, B;
			if (F > 1e-12) {
				var V = p(F / h * s(P)), H = p(F / g * s(P));
				(te -= V * 2) > 1e-12 ? (V *= O ? 1 : -1, j += V, M -= V) : (te = 0, j = M = (_ + v) / 2), (N -= H * 2) > 1e-12 ? (H *= O ? 1 : -1, k += H, A -= H) : (N = 0, k = A = (_ + v) / 2);
			}
			var U = g * i(k), W = g * s(k), G = h * i(M), K = h * s(M);
			if (I > 1e-12) {
				var q = g * i(A), J = g * s(A), ne = h * i(j), Y = h * s(j), X;
				if (y < l) {
					if (X = b(U, W, ne, Y, q, J, G, K)) {
						var re = U - X[0], Z = W - X[1], ie = q - X[0], Q = J - X[1], ae = 1 / s(f((re * ie + Z * Q) / (c(re * re + Z * Z) * c(ie * ie + Q * Q))) / 2), $ = c(X[0] * X[0] + X[1] * X[1]);
						L = o(I, (h - $) / (ae - 1)), R = o(I, (g - $) / (ae + 1));
					} else L = R = 0;
				}
			}
			N > 1e-12 ? R > 1e-12 ? (z = x(ne, Y, U, W, g, R, O), B = x(q, J, G, K, g, R, O), D.moveTo(z.cx + z.x01, z.cy + z.y01), R < I ? D.arc(z.cx, z.cy, R, r(z.y01, z.x01), r(B.y01, B.x01), !O) : (D.arc(z.cx, z.cy, R, r(z.y01, z.x01), r(z.y11, z.x11), !O), D.arc(0, 0, g, r(z.cy + z.y11, z.cx + z.x11), r(B.cy + B.y11, B.cx + B.x11), !O), D.arc(B.cx, B.cy, R, r(B.y11, B.x11), r(B.y01, B.x01), !O))) : (D.moveTo(U, W), D.arc(0, 0, g, k, A, !O)) : D.moveTo(U, W), !(h > 1e-12) || !(te > 1e-12) ? D.lineTo(G, K) : L > 1e-12 ? (z = x(G, K, q, J, h, -L, O), B = x(U, W, ne, Y, h, -L, O), D.lineTo(z.cx + z.x01, z.cy + z.y01), L < I ? D.arc(z.cx, z.cy, L, r(z.y01, z.x01), r(B.y01, B.x01), !O) : (D.arc(z.cx, z.cy, L, r(z.y01, z.x01), r(z.y11, z.x11), !O), D.arc(0, 0, h, r(z.cy + z.y11, z.cx + z.x11), r(B.cy + B.y11, B.cx + B.x11), O), D.arc(B.cx, B.cy, L, r(B.y11, B.x11), r(B.y01, B.x01), !O))) : D.arc(0, 0, h, M, j, O);
		}
		if (D.closePath(), t) return D = null, t + "" || null;
	}
	return O.centroid = function() {
		var t = (+e.apply(this, arguments) + +a.apply(this, arguments)) / 2, n = (+w.apply(this, arguments) + +T.apply(this, arguments)) / 2 - l / 2;
		return [i(n) * t, s(n) * t];
	}, O.innerRadius = function(n) {
		return arguments.length ? (e = typeof n == "function" ? n : t(+n), O) : e;
	}, O.outerRadius = function(e) {
		return arguments.length ? (a = typeof e == "function" ? e : t(+e), O) : a;
	}, O.cornerRadius = function(e) {
		return arguments.length ? (S = typeof e == "function" ? e : t(+e), O) : S;
	}, O.padRadius = function(e) {
		return arguments.length ? (C = e == null ? null : typeof e == "function" ? e : t(+e), O) : C;
	}, O.startAngle = function(e) {
		return arguments.length ? (w = typeof e == "function" ? e : t(+e), O) : w;
	}, O.endAngle = function(e) {
		return arguments.length ? (T = typeof e == "function" ? e : t(+e), O) : T;
	}, O.padAngle = function(e) {
		return arguments.length ? (E = typeof e == "function" ? e : t(+e), O) : E;
	}, O.context = function(e) {
		return arguments.length ? (D = e ?? null, O) : D;
	}, O;
}
Array.prototype.slice;
function C(e) {
	return typeof e == "object" && "length" in e ? e : Array.from(e);
}
//#endregion
//#region node_modules/d3-shape/src/curve/linear.js
function w(e) {
	this._context = e;
}
w.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._point = 0;
	},
	lineEnd: function() {
		(this._line || this._line !== 0 && this._point === 1) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1, this._line ? this._context.lineTo(e, t) : this._context.moveTo(e, t);
				break;
			case 1: this._point = 2;
			default: this._context.lineTo(e, t);
		}
	}
};
function T(e) {
	return new w(e);
}
//#endregion
//#region node_modules/d3-shape/src/point.js
function E(e) {
	return e[0];
}
function D(e) {
	return e[1];
}
//#endregion
//#region node_modules/d3-shape/src/line.js
function ee(e, n) {
	var r = t(!0), i = null, a = T, o = null, s = m(c);
	e = typeof e == "function" ? e : e === void 0 ? E : t(e), n = typeof n == "function" ? n : n === void 0 ? D : t(n);
	function c(t) {
		var c, l = (t = C(t)).length, u, d = !1, f;
		for (i ?? (o = a(f = s())), c = 0; c <= l; ++c) !(c < l && r(u = t[c], c, t)) === d && ((d = !d) ? o.lineStart() : o.lineEnd()), d && o.point(+e(u, c, t), +n(u, c, t));
		if (f) return o = null, f + "" || null;
	}
	return c.x = function(n) {
		return arguments.length ? (e = typeof n == "function" ? n : t(+n), c) : e;
	}, c.y = function(e) {
		return arguments.length ? (n = typeof e == "function" ? e : t(+e), c) : n;
	}, c.defined = function(e) {
		return arguments.length ? (r = typeof e == "function" ? e : t(!!e), c) : r;
	}, c.curve = function(e) {
		return arguments.length ? (a = e, i != null && (o = a(i)), c) : a;
	}, c.context = function(e) {
		return arguments.length ? (e == null ? i = o = null : o = a(i = e), c) : i;
	}, c;
}
//#endregion
//#region node_modules/d3-shape/src/descending.js
function O(e, t) {
	return t < e ? -1 : t > e ? 1 : t >= e ? 0 : NaN;
}
//#endregion
//#region node_modules/d3-shape/src/identity.js
function k(e) {
	return e;
}
//#endregion
//#region node_modules/d3-shape/src/pie.js
function A() {
	var e = k, n = O, r = null, i = t(0), a = t(d), o = t(0);
	function s(t) {
		var s, c = (t = C(t)).length, l, u, f = 0, p = Array(c), m = Array(c), h = +i.apply(this, arguments), g = Math.min(d, Math.max(-d, a.apply(this, arguments) - h)), _, v = Math.min(Math.abs(g) / c, o.apply(this, arguments)), y = v * (g < 0 ? -1 : 1), b;
		for (s = 0; s < c; ++s) (b = m[p[s] = s] = +e(t[s], s, t)) > 0 && (f += b);
		for (n == null ? r != null && p.sort(function(e, n) {
			return r(t[e], t[n]);
		}) : p.sort(function(e, t) {
			return n(m[e], m[t]);
		}), s = 0, u = f ? (g - c * y) / f : 0; s < c; ++s, h = _) l = p[s], b = m[l], _ = h + (b > 0 ? b * u : 0) + y, m[l] = {
			data: t[l],
			index: s,
			value: b,
			startAngle: h,
			endAngle: _,
			padAngle: v
		};
		return m;
	}
	return s.value = function(n) {
		return arguments.length ? (e = typeof n == "function" ? n : t(+n), s) : e;
	}, s.sortValues = function(e) {
		return arguments.length ? (n = e, r = null, s) : n;
	}, s.sort = function(e) {
		return arguments.length ? (r = e, n = null, s) : r;
	}, s.startAngle = function(e) {
		return arguments.length ? (i = typeof e == "function" ? e : t(+e), s) : i;
	}, s.endAngle = function(e) {
		return arguments.length ? (a = typeof e == "function" ? e : t(+e), s) : a;
	}, s.padAngle = function(e) {
		return arguments.length ? (o = typeof e == "function" ? e : t(+e), s) : o;
	}, s;
}
//#endregion
//#region node_modules/d3-shape/src/curve/bump.js
var j = class {
	constructor(e, t) {
		this._context = e, this._x = t;
	}
	areaStart() {
		this._line = 0;
	}
	areaEnd() {
		this._line = NaN;
	}
	lineStart() {
		this._point = 0;
	}
	lineEnd() {
		(this._line || this._line !== 0 && this._point === 1) && this._context.closePath(), this._line = 1 - this._line;
	}
	point(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1, this._line ? this._context.lineTo(e, t) : this._context.moveTo(e, t);
				break;
			case 1: this._point = 2;
			default: this._x ? this._context.bezierCurveTo(this._x0 = (this._x0 + e) / 2, this._y0, this._x0, t, e, t) : this._context.bezierCurveTo(this._x0, this._y0 = (this._y0 + t) / 2, e, this._y0, e, t);
		}
		this._x0 = e, this._y0 = t;
	}
};
function M(e) {
	return new j(e, !0);
}
function te(e) {
	return new j(e, !1);
}
//#endregion
//#region node_modules/d3-shape/src/noop.js
function N() {}
//#endregion
//#region node_modules/d3-shape/src/curve/basis.js
function P(e, t, n) {
	e._context.bezierCurveTo((2 * e._x0 + e._x1) / 3, (2 * e._y0 + e._y1) / 3, (e._x0 + 2 * e._x1) / 3, (e._y0 + 2 * e._y1) / 3, (e._x0 + 4 * e._x1 + t) / 6, (e._y0 + 4 * e._y1 + n) / 6);
}
function F(e) {
	this._context = e;
}
F.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x0 = this._x1 = this._y0 = this._y1 = NaN, this._point = 0;
	},
	lineEnd: function() {
		switch (this._point) {
			case 3: P(this, this._x1, this._y1);
			case 2: this._context.lineTo(this._x1, this._y1);
		}
		(this._line || this._line !== 0 && this._point === 1) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1, this._line ? this._context.lineTo(e, t) : this._context.moveTo(e, t);
				break;
			case 1:
				this._point = 2;
				break;
			case 2: this._point = 3, this._context.lineTo((5 * this._x0 + this._x1) / 6, (5 * this._y0 + this._y1) / 6);
			default: P(this, e, t);
		}
		this._x0 = this._x1, this._x1 = e, this._y0 = this._y1, this._y1 = t;
	}
};
function I(e) {
	return new F(e);
}
//#endregion
//#region node_modules/d3-shape/src/curve/basisClosed.js
function L(e) {
	this._context = e;
}
L.prototype = {
	areaStart: N,
	areaEnd: N,
	lineStart: function() {
		this._x0 = this._x1 = this._x2 = this._x3 = this._x4 = this._y0 = this._y1 = this._y2 = this._y3 = this._y4 = NaN, this._point = 0;
	},
	lineEnd: function() {
		switch (this._point) {
			case 1:
				this._context.moveTo(this._x2, this._y2), this._context.closePath();
				break;
			case 2:
				this._context.moveTo((this._x2 + 2 * this._x3) / 3, (this._y2 + 2 * this._y3) / 3), this._context.lineTo((this._x3 + 2 * this._x2) / 3, (this._y3 + 2 * this._y2) / 3), this._context.closePath();
				break;
			case 3: this.point(this._x2, this._y2), this.point(this._x3, this._y3), this.point(this._x4, this._y4);
		}
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1, this._x2 = e, this._y2 = t;
				break;
			case 1:
				this._point = 2, this._x3 = e, this._y3 = t;
				break;
			case 2:
				this._point = 3, this._x4 = e, this._y4 = t, this._context.moveTo((this._x0 + 4 * this._x1 + e) / 6, (this._y0 + 4 * this._y1 + t) / 6);
				break;
			default: P(this, e, t);
		}
		this._x0 = this._x1, this._x1 = e, this._y0 = this._y1, this._y1 = t;
	}
};
function R(e) {
	return new L(e);
}
//#endregion
//#region node_modules/d3-shape/src/curve/basisOpen.js
function z(e) {
	this._context = e;
}
z.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x0 = this._x1 = this._y0 = this._y1 = NaN, this._point = 0;
	},
	lineEnd: function() {
		(this._line || this._line !== 0 && this._point === 3) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1;
				break;
			case 1:
				this._point = 2;
				break;
			case 2:
				this._point = 3;
				var n = (this._x0 + 4 * this._x1 + e) / 6, r = (this._y0 + 4 * this._y1 + t) / 6;
				this._line ? this._context.lineTo(n, r) : this._context.moveTo(n, r);
				break;
			case 3: this._point = 4;
			default: P(this, e, t);
		}
		this._x0 = this._x1, this._x1 = e, this._y0 = this._y1, this._y1 = t;
	}
};
function B(e) {
	return new z(e);
}
//#endregion
//#region node_modules/d3-shape/src/curve/bundle.js
function V(e, t) {
	this._basis = new F(e), this._beta = t;
}
V.prototype = {
	lineStart: function() {
		this._x = [], this._y = [], this._basis.lineStart();
	},
	lineEnd: function() {
		var e = this._x, t = this._y, n = e.length - 1;
		if (n > 0) for (var r = e[0], i = t[0], a = e[n] - r, o = t[n] - i, s = -1, c; ++s <= n;) c = s / n, this._basis.point(this._beta * e[s] + (1 - this._beta) * (r + c * a), this._beta * t[s] + (1 - this._beta) * (i + c * o));
		this._x = this._y = null, this._basis.lineEnd();
	},
	point: function(e, t) {
		this._x.push(+e), this._y.push(+t);
	}
};
var H = (function e(t) {
	function n(e) {
		return t === 1 ? new F(e) : new V(e, t);
	}
	return n.beta = function(t) {
		return e(+t);
	}, n;
})(.85);
//#endregion
//#region node_modules/d3-shape/src/curve/cardinal.js
function U(e, t, n) {
	e._context.bezierCurveTo(e._x1 + e._k * (e._x2 - e._x0), e._y1 + e._k * (e._y2 - e._y0), e._x2 + e._k * (e._x1 - t), e._y2 + e._k * (e._y1 - n), e._x2, e._y2);
}
function W(e, t) {
	this._context = e, this._k = (1 - t) / 6;
}
W.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x0 = this._x1 = this._x2 = this._y0 = this._y1 = this._y2 = NaN, this._point = 0;
	},
	lineEnd: function() {
		switch (this._point) {
			case 2:
				this._context.lineTo(this._x2, this._y2);
				break;
			case 3: U(this, this._x1, this._y1);
		}
		(this._line || this._line !== 0 && this._point === 1) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1, this._line ? this._context.lineTo(e, t) : this._context.moveTo(e, t);
				break;
			case 1:
				this._point = 2, this._x1 = e, this._y1 = t;
				break;
			case 2: this._point = 3;
			default: U(this, e, t);
		}
		this._x0 = this._x1, this._x1 = this._x2, this._x2 = e, this._y0 = this._y1, this._y1 = this._y2, this._y2 = t;
	}
};
var G = (function e(t) {
	function n(e) {
		return new W(e, t);
	}
	return n.tension = function(t) {
		return e(+t);
	}, n;
})(0);
//#endregion
//#region node_modules/d3-shape/src/curve/cardinalClosed.js
function K(e, t) {
	this._context = e, this._k = (1 - t) / 6;
}
K.prototype = {
	areaStart: N,
	areaEnd: N,
	lineStart: function() {
		this._x0 = this._x1 = this._x2 = this._x3 = this._x4 = this._x5 = this._y0 = this._y1 = this._y2 = this._y3 = this._y4 = this._y5 = NaN, this._point = 0;
	},
	lineEnd: function() {
		switch (this._point) {
			case 1:
				this._context.moveTo(this._x3, this._y3), this._context.closePath();
				break;
			case 2:
				this._context.lineTo(this._x3, this._y3), this._context.closePath();
				break;
			case 3: this.point(this._x3, this._y3), this.point(this._x4, this._y4), this.point(this._x5, this._y5);
		}
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1, this._x3 = e, this._y3 = t;
				break;
			case 1:
				this._point = 2, this._context.moveTo(this._x4 = e, this._y4 = t);
				break;
			case 2:
				this._point = 3, this._x5 = e, this._y5 = t;
				break;
			default: U(this, e, t);
		}
		this._x0 = this._x1, this._x1 = this._x2, this._x2 = e, this._y0 = this._y1, this._y1 = this._y2, this._y2 = t;
	}
};
var q = (function e(t) {
	function n(e) {
		return new K(e, t);
	}
	return n.tension = function(t) {
		return e(+t);
	}, n;
})(0);
//#endregion
//#region node_modules/d3-shape/src/curve/cardinalOpen.js
function J(e, t) {
	this._context = e, this._k = (1 - t) / 6;
}
J.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x0 = this._x1 = this._x2 = this._y0 = this._y1 = this._y2 = NaN, this._point = 0;
	},
	lineEnd: function() {
		(this._line || this._line !== 0 && this._point === 3) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1;
				break;
			case 1:
				this._point = 2;
				break;
			case 2:
				this._point = 3, this._line ? this._context.lineTo(this._x2, this._y2) : this._context.moveTo(this._x2, this._y2);
				break;
			case 3: this._point = 4;
			default: U(this, e, t);
		}
		this._x0 = this._x1, this._x1 = this._x2, this._x2 = e, this._y0 = this._y1, this._y1 = this._y2, this._y2 = t;
	}
};
var ne = (function e(t) {
	function n(e) {
		return new J(e, t);
	}
	return n.tension = function(t) {
		return e(+t);
	}, n;
})(0);
//#endregion
//#region node_modules/d3-shape/src/curve/catmullRom.js
function Y(e, t, n) {
	var r = e._x1, i = e._y1, a = e._x2, o = e._y2;
	if (e._l01_a > 1e-12) {
		var s = 2 * e._l01_2a + 3 * e._l01_a * e._l12_a + e._l12_2a, c = 3 * e._l01_a * (e._l01_a + e._l12_a);
		r = (r * s - e._x0 * e._l12_2a + e._x2 * e._l01_2a) / c, i = (i * s - e._y0 * e._l12_2a + e._y2 * e._l01_2a) / c;
	}
	if (e._l23_a > 1e-12) {
		var l = 2 * e._l23_2a + 3 * e._l23_a * e._l12_a + e._l12_2a, u = 3 * e._l23_a * (e._l23_a + e._l12_a);
		a = (a * l + e._x1 * e._l23_2a - t * e._l12_2a) / u, o = (o * l + e._y1 * e._l23_2a - n * e._l12_2a) / u;
	}
	e._context.bezierCurveTo(r, i, a, o, e._x2, e._y2);
}
function X(e, t) {
	this._context = e, this._alpha = t;
}
X.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x0 = this._x1 = this._x2 = this._y0 = this._y1 = this._y2 = NaN, this._l01_a = this._l12_a = this._l23_a = this._l01_2a = this._l12_2a = this._l23_2a = this._point = 0;
	},
	lineEnd: function() {
		switch (this._point) {
			case 2:
				this._context.lineTo(this._x2, this._y2);
				break;
			case 3: this.point(this._x2, this._y2);
		}
		(this._line || this._line !== 0 && this._point === 1) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		if (e = +e, t = +t, this._point) {
			var n = this._x2 - e, r = this._y2 - t;
			this._l23_a = Math.sqrt(this._l23_2a = (n * n + r * r) ** +this._alpha);
		}
		switch (this._point) {
			case 0:
				this._point = 1, this._line ? this._context.lineTo(e, t) : this._context.moveTo(e, t);
				break;
			case 1:
				this._point = 2;
				break;
			case 2: this._point = 3;
			default: Y(this, e, t);
		}
		this._l01_a = this._l12_a, this._l12_a = this._l23_a, this._l01_2a = this._l12_2a, this._l12_2a = this._l23_2a, this._x0 = this._x1, this._x1 = this._x2, this._x2 = e, this._y0 = this._y1, this._y1 = this._y2, this._y2 = t;
	}
};
var re = (function e(t) {
	function n(e) {
		return t ? new X(e, t) : new W(e, 0);
	}
	return n.alpha = function(t) {
		return e(+t);
	}, n;
})(.5);
//#endregion
//#region node_modules/d3-shape/src/curve/catmullRomClosed.js
function Z(e, t) {
	this._context = e, this._alpha = t;
}
Z.prototype = {
	areaStart: N,
	areaEnd: N,
	lineStart: function() {
		this._x0 = this._x1 = this._x2 = this._x3 = this._x4 = this._x5 = this._y0 = this._y1 = this._y2 = this._y3 = this._y4 = this._y5 = NaN, this._l01_a = this._l12_a = this._l23_a = this._l01_2a = this._l12_2a = this._l23_2a = this._point = 0;
	},
	lineEnd: function() {
		switch (this._point) {
			case 1:
				this._context.moveTo(this._x3, this._y3), this._context.closePath();
				break;
			case 2:
				this._context.lineTo(this._x3, this._y3), this._context.closePath();
				break;
			case 3: this.point(this._x3, this._y3), this.point(this._x4, this._y4), this.point(this._x5, this._y5);
		}
	},
	point: function(e, t) {
		if (e = +e, t = +t, this._point) {
			var n = this._x2 - e, r = this._y2 - t;
			this._l23_a = Math.sqrt(this._l23_2a = (n * n + r * r) ** +this._alpha);
		}
		switch (this._point) {
			case 0:
				this._point = 1, this._x3 = e, this._y3 = t;
				break;
			case 1:
				this._point = 2, this._context.moveTo(this._x4 = e, this._y4 = t);
				break;
			case 2:
				this._point = 3, this._x5 = e, this._y5 = t;
				break;
			default: Y(this, e, t);
		}
		this._l01_a = this._l12_a, this._l12_a = this._l23_a, this._l01_2a = this._l12_2a, this._l12_2a = this._l23_2a, this._x0 = this._x1, this._x1 = this._x2, this._x2 = e, this._y0 = this._y1, this._y1 = this._y2, this._y2 = t;
	}
};
var ie = (function e(t) {
	function n(e) {
		return t ? new Z(e, t) : new K(e, 0);
	}
	return n.alpha = function(t) {
		return e(+t);
	}, n;
})(.5);
//#endregion
//#region node_modules/d3-shape/src/curve/catmullRomOpen.js
function Q(e, t) {
	this._context = e, this._alpha = t;
}
Q.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x0 = this._x1 = this._x2 = this._y0 = this._y1 = this._y2 = NaN, this._l01_a = this._l12_a = this._l23_a = this._l01_2a = this._l12_2a = this._l23_2a = this._point = 0;
	},
	lineEnd: function() {
		(this._line || this._line !== 0 && this._point === 3) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		if (e = +e, t = +t, this._point) {
			var n = this._x2 - e, r = this._y2 - t;
			this._l23_a = Math.sqrt(this._l23_2a = (n * n + r * r) ** +this._alpha);
		}
		switch (this._point) {
			case 0:
				this._point = 1;
				break;
			case 1:
				this._point = 2;
				break;
			case 2:
				this._point = 3, this._line ? this._context.lineTo(this._x2, this._y2) : this._context.moveTo(this._x2, this._y2);
				break;
			case 3: this._point = 4;
			default: Y(this, e, t);
		}
		this._l01_a = this._l12_a, this._l12_a = this._l23_a, this._l01_2a = this._l12_2a, this._l12_2a = this._l23_2a, this._x0 = this._x1, this._x1 = this._x2, this._x2 = e, this._y0 = this._y1, this._y1 = this._y2, this._y2 = t;
	}
};
var ae = (function e(t) {
	function n(e) {
		return t ? new Q(e, t) : new J(e, 0);
	}
	return n.alpha = function(t) {
		return e(+t);
	}, n;
})(.5);
//#endregion
//#region node_modules/d3-shape/src/curve/linearClosed.js
function $(e) {
	this._context = e;
}
$.prototype = {
	areaStart: N,
	areaEnd: N,
	lineStart: function() {
		this._point = 0;
	},
	lineEnd: function() {
		this._point && this._context.closePath();
	},
	point: function(e, t) {
		e = +e, t = +t, this._point ? this._context.lineTo(e, t) : (this._point = 1, this._context.moveTo(e, t));
	}
};
function oe(e) {
	return new $(e);
}
//#endregion
//#region node_modules/d3-shape/src/curve/monotone.js
function se(e) {
	return e < 0 ? -1 : 1;
}
function ce(e, t, n) {
	var r = e._x1 - e._x0, i = t - e._x1, a = (e._y1 - e._y0) / (r || i < 0 && -0), o = (n - e._y1) / (i || r < 0 && -0), s = (a * i + o * r) / (r + i);
	return (se(a) + se(o)) * Math.min(Math.abs(a), Math.abs(o), .5 * Math.abs(s)) || 0;
}
function le(e, t) {
	var n = e._x1 - e._x0;
	return n ? (3 * (e._y1 - e._y0) / n - t) / 2 : t;
}
function ue(e, t, n) {
	var r = e._x0, i = e._y0, a = e._x1, o = e._y1, s = (a - r) / 3;
	e._context.bezierCurveTo(r + s, i + s * t, a - s, o - s * n, a, o);
}
function de(e) {
	this._context = e;
}
de.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x0 = this._x1 = this._y0 = this._y1 = this._t0 = NaN, this._point = 0;
	},
	lineEnd: function() {
		switch (this._point) {
			case 2:
				this._context.lineTo(this._x1, this._y1);
				break;
			case 3: ue(this, this._t0, le(this, this._t0));
		}
		(this._line || this._line !== 0 && this._point === 1) && this._context.closePath(), this._line = 1 - this._line;
	},
	point: function(e, t) {
		var n = NaN;
		if (e = +e, t = +t, e !== this._x1 || t !== this._y1) {
			switch (this._point) {
				case 0:
					this._point = 1, this._line ? this._context.lineTo(e, t) : this._context.moveTo(e, t);
					break;
				case 1:
					this._point = 2;
					break;
				case 2:
					this._point = 3, ue(this, le(this, n = ce(this, e, t)), n);
					break;
				default: ue(this, this._t0, n = ce(this, e, t));
			}
			this._x0 = this._x1, this._x1 = e, this._y0 = this._y1, this._y1 = t, this._t0 = n;
		}
	}
};
function fe(e) {
	this._context = new pe(e);
}
(fe.prototype = Object.create(de.prototype)).point = function(e, t) {
	de.prototype.point.call(this, t, e);
};
function pe(e) {
	this._context = e;
}
pe.prototype = {
	moveTo: function(e, t) {
		this._context.moveTo(t, e);
	},
	closePath: function() {
		this._context.closePath();
	},
	lineTo: function(e, t) {
		this._context.lineTo(t, e);
	},
	bezierCurveTo: function(e, t, n, r, i, a) {
		this._context.bezierCurveTo(t, e, r, n, a, i);
	}
};
function me(e) {
	return new de(e);
}
function he(e) {
	return new fe(e);
}
//#endregion
//#region node_modules/d3-shape/src/curve/natural.js
function ge(e) {
	this._context = e;
}
ge.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x = [], this._y = [];
	},
	lineEnd: function() {
		var e = this._x, t = this._y, n = e.length;
		if (n) {
			if (this._line ? this._context.lineTo(e[0], t[0]) : this._context.moveTo(e[0], t[0]), n === 2) this._context.lineTo(e[1], t[1]);
			else for (var r = _e(e), i = _e(t), a = 0, o = 1; o < n; ++a, ++o) this._context.bezierCurveTo(r[0][a], i[0][a], r[1][a], i[1][a], e[o], t[o]);
		}
		(this._line || this._line !== 0 && n === 1) && this._context.closePath(), this._line = 1 - this._line, this._x = this._y = null;
	},
	point: function(e, t) {
		this._x.push(+e), this._y.push(+t);
	}
};
function _e(e) {
	var t, n = e.length - 1, r, i = Array(n), a = Array(n), o = Array(n);
	for (i[0] = 0, a[0] = 2, o[0] = e[0] + 2 * e[1], t = 1; t < n - 1; ++t) i[t] = 1, a[t] = 4, o[t] = 4 * e[t] + 2 * e[t + 1];
	for (i[n - 1] = 2, a[n - 1] = 7, o[n - 1] = 8 * e[n - 1] + e[n], t = 1; t < n; ++t) r = i[t] / a[t - 1], a[t] -= r, o[t] -= r * o[t - 1];
	for (i[n - 1] = o[n - 1] / a[n - 1], t = n - 2; t >= 0; --t) i[t] = (o[t] - i[t + 1]) / a[t];
	for (a[n - 1] = (e[n] + i[n - 1]) / 2, t = 0; t < n - 1; ++t) a[t] = 2 * e[t + 1] - i[t + 1];
	return [i, a];
}
function ve(e) {
	return new ge(e);
}
//#endregion
//#region node_modules/d3-shape/src/curve/step.js
function ye(e, t) {
	this._context = e, this._t = t;
}
ye.prototype = {
	areaStart: function() {
		this._line = 0;
	},
	areaEnd: function() {
		this._line = NaN;
	},
	lineStart: function() {
		this._x = this._y = NaN, this._point = 0;
	},
	lineEnd: function() {
		0 < this._t && this._t < 1 && this._point === 2 && this._context.lineTo(this._x, this._y), (this._line || this._line !== 0 && this._point === 1) && this._context.closePath(), this._line >= 0 && (this._t = 1 - this._t, this._line = 1 - this._line);
	},
	point: function(e, t) {
		switch (e = +e, t = +t, this._point) {
			case 0:
				this._point = 1, this._line ? this._context.lineTo(e, t) : this._context.moveTo(e, t);
				break;
			case 1: this._point = 2;
			default: if (this._t <= 0) this._context.lineTo(this._x, t), this._context.lineTo(e, t);
			else {
				var n = this._x * (1 - this._t) + e * this._t;
				this._context.lineTo(n, this._y), this._context.lineTo(n, t);
			}
		}
		this._x = e, this._y = t;
	}
};
function be(e) {
	return new ye(e, .5);
}
function xe(e) {
	return new ye(e, 0);
}
function Se(e) {
	return new ye(e, 1);
}
//#endregion
export { S as C, T as S, I as _, me as a, A as b, ae as c, ne as d, q as f, R as g, B as h, ve as i, ie as l, H as m, xe as n, he as o, G as p, be as r, oe as s, Se as t, re as u, M as v, ee as x, te as y };
