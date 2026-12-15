import { c as e, d as t, f as n, s as r, u as i } from "./npm-d3-CXF-ej7e.mjs";
//#region node_modules/d3-color/src/math.js
var a = Math.PI / 180, o = 180 / Math.PI, s = 18, c = .96422, l = 1, u = .82521, d = 4 / 29, f = 6 / 29, p = 3 * f * f, m = f * f * f;
function h(t) {
	if (t instanceof _) return new _(t.l, t.a, t.b, t.opacity);
	if (t instanceof w) return T(t);
	t instanceof e || (t = i(t));
	var n = x(t.r), r = x(t.g), a = x(t.b), o = v((.2225045 * n + .7168786 * r + .0606169 * a) / l), s, d;
	return n === r && r === a ? s = d = o : (s = v((.4360747 * n + .3850649 * r + .1430804 * a) / c), d = v((.0139322 * n + .0971045 * r + .7141733 * a) / u)), new _(116 * o - 16, 500 * (s - o), 200 * (o - d), t.opacity);
}
function g(e, t, n, r) {
	return arguments.length === 1 ? h(e) : new _(e, t, n, r ?? 1);
}
function _(e, t, n, r) {
	this.l = +e, this.a = +t, this.b = +n, this.opacity = +r;
}
t(_, g, n(r, {
	brighter(e) {
		return new _(this.l + s * (e ?? 1), this.a, this.b, this.opacity);
	},
	darker(e) {
		return new _(this.l - s * (e ?? 1), this.a, this.b, this.opacity);
	},
	rgb() {
		var t = (this.l + 16) / 116, n = isNaN(this.a) ? t : t + this.a / 500, r = isNaN(this.b) ? t : t - this.b / 200;
		return n = c * y(n), t = l * y(t), r = u * y(r), new e(b(3.1338561 * n - 1.6168667 * t - .4906146 * r), b(-.9787684 * n + 1.9161415 * t + .033454 * r), b(.0719453 * n - .2289914 * t + 1.4052427 * r), this.opacity);
	}
}));
function v(e) {
	return e > m ? e ** (1 / 3) : e / p + d;
}
function y(e) {
	return e > f ? e * e * e : p * (e - d);
}
function b(e) {
	return 255 * (e <= .0031308 ? 12.92 * e : 1.055 * e ** (1 / 2.4) - .055);
}
function x(e) {
	return (e /= 255) <= .04045 ? e / 12.92 : ((e + .055) / 1.055) ** 2.4;
}
function S(e) {
	if (e instanceof w) return new w(e.h, e.c, e.l, e.opacity);
	if (e instanceof _ || (e = h(e)), e.a === 0 && e.b === 0) return new w(NaN, 0 < e.l && e.l < 100 ? 0 : NaN, e.l, e.opacity);
	var t = Math.atan2(e.b, e.a) * o;
	return new w(t < 0 ? t + 360 : t, Math.sqrt(e.a * e.a + e.b * e.b), e.l, e.opacity);
}
function C(e, t, n, r) {
	return arguments.length === 1 ? S(e) : new w(e, t, n, r ?? 1);
}
function w(e, t, n, r) {
	this.h = +e, this.c = +t, this.l = +n, this.opacity = +r;
}
function T(e) {
	if (isNaN(e.h)) return new _(e.l, 0, 0, e.opacity);
	var t = e.h * a;
	return new _(e.l, Math.cos(t) * e.c, Math.sin(t) * e.c, e.opacity);
}
t(w, C, n(r, {
	brighter(e) {
		return new w(this.h, this.c, this.l + s * (e ?? 1), this.opacity);
	},
	darker(e) {
		return new w(this.h, this.c, this.l - s * (e ?? 1), this.opacity);
	},
	rgb() {
		return T(this).rgb();
	}
}));
//#endregion
export { C as t };
