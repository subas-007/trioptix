/**
 * R3-1: the second sign-in step. The password step's challenge is kept in a short-lived httpOnly
 * cookie (never in the URL, never readable by scripts) until the second step uses it.
 */
import type { Cookies } from '@sveltejs/kit';

export const CHALLENGE_COOKIE = 'two_factor';
const MINUTES = 5;

export type Step = 'verify' | 'enroll';

export interface Challenge {
	step: Step;
	challenge: string;
	methods: string[];
	next: string;
}

export function setChallenge(cookies: Cookies, value: Challenge, secure: boolean): void {
	cookies.set(CHALLENGE_COOKIE, JSON.stringify(value), {
		path: '/login',
		httpOnly: true,
		sameSite: 'lax',
		secure,
		maxAge: MINUTES * 60
	});
}

export function readChallenge(cookies: Cookies, step: Step): Challenge | null {
	const raw = cookies.get(CHALLENGE_COOKIE);
	if (!raw) return null;
	try {
		const value = JSON.parse(raw) as Partial<Challenge>;
		if (value.step !== step || typeof value.challenge !== 'string' || !value.challenge) return null;
		return {
			step,
			challenge: value.challenge,
			methods: Array.isArray(value.methods) ? value.methods.map(String) : [],
			next: typeof value.next === 'string' ? value.next : '/'
		};
	} catch {
		return null;
	}
}

export function clearChallenge(cookies: Cookies): void {
	cookies.delete(CHALLENGE_COOKIE, { path: '/login' });
}
