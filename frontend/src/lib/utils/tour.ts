/**
 * New-user product tour (release 2, request 5), on driver.js (MIT). It starts once, on the first
 * sign-in (the `tour_completed` preference, with localStorage for this browser), can be skipped at
 * any step, and restarts from the account menu or the Help page. Steps point at the app's own
 * shell, so they work on any page; a step whose element is not on screen (small screens, a folded
 * group, a role without the item) is shown centred or, for admin-only steps, left out.
 */
import { m } from '#lib/paraglide/messages.js';
import type { CurrentUser } from '#lib/types.ts';
import { holdsAnywhere } from './crud.ts';

export const TOUR_STORAGE = 'trioptix.tourDone';

export interface TourStep {
	id: string;
	/** Selectors tried in order; the first one visible on screen is highlighted. */
	targets: string[];
	title: () => string;
	body: () => string;
	/** Shown only to users who hold this permission somewhere. */
	needs?: string;
}

export const TOUR_STEPS: TourStep[] = [
	{ id: 'welcome', targets: [], title: () => m.tour_welcome_title(), body: () => m.tour_welcome_body() },
	{
		id: 'nav',
		targets: ['[data-tour="nav"]'],
		title: () => m.tour_nav_title(),
		body: () => m.tour_nav_body()
	},
	{
		id: 'add',
		targets: ['[data-tour="add"]', 'nav a[href="/assets"]', 'nav a[href="/vulnerabilities"]'],
		title: () => m.tour_add_title(),
		body: () => m.tour_add_body()
	},
	{
		id: 'field-help',
		targets: ['[data-tour="field-help"]'],
		title: () => m.tour_field_help_title(),
		body: () => m.tour_field_help_body()
	},
	{
		id: 'customizer',
		targets: ['nav a[href="/form-customizer"]', '[data-tour="nav-group-administration"]'],
		title: () => m.tour_customizer_title(),
		body: () => m.tour_customizer_body(),
		needs: 'change_formschema'
	},
	{
		id: 'api-hub',
		targets: ['nav a[href="/integrations"]'],
		title: () => m.tour_hub_title(),
		body: () => m.tour_hub_body(),
		needs: 'view_connection'
	},
	{
		id: 'third-party',
		targets: ['nav a[href="/third-party"]', 'nav a[href="/vendors"]'],
		title: () => m.tour_third_party_title(),
		body: () => m.tour_third_party_body(),
		needs: 'view_vendor'
	},
	{
		id: 'dashboard',
		targets: ['[data-tour="dashboard-charts"]', 'nav a[href="/analytics"]'],
		title: () => m.tour_dashboard_title(),
		body: () => m.tour_dashboard_body()
	}
];

/** The steps this user gets, in order. */
export function stepsFor(user: Pick<CurrentUser, 'permissions'>): TourStep[] {
	return TOUR_STEPS.filter((s) => !s.needs || holdsAnywhere(user.permissions, s.needs));
}

function visible(el: Element | null): el is HTMLElement {
	if (!(el instanceof HTMLElement)) return false;
	const box = el.getBoundingClientRect();
	return box.width > 0 && box.height > 0 && getComputedStyle(el).visibility !== 'hidden';
}

/** The first target of a step that is on screen now, if any. */
export function targetOf(step: TourStep, root: ParentNode = document): HTMLElement | undefined {
	// The menu exists twice (desktop and the mobile drawer): take the copy on screen.
	for (const selector of step.targets) {
		for (const el of root.querySelectorAll(selector)) if (visible(el)) return el;
	}
	return undefined;
}

/** Whether the tour should start by itself for this user, in this browser. */
export function shouldAutoStart(user: Pick<CurrentUser, 'preferences'>, storage: Storage): boolean {
	return !user.preferences.tour_completed && storage.getItem(TOUR_STORAGE) !== '1';
}

async function markDone(): Promise<void> {
	localStorage.setItem(TOUR_STORAGE, '1');
	await fetch('/fe-api/iam/current-user/', {
		method: 'PATCH',
		keepalive: true, // finishes even if the user leaves the page right after Skip
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ preferences: { tour_completed: true } })
	}).catch(() => undefined);
}

let running = false;

/** Start (or restart) the tour. Finishing, skipping or closing it counts as completed. */
export async function startTour(user: Pick<CurrentUser, 'permissions'>): Promise<void> {
	if (running) return;
	running = true;
	const [{ driver }] = await Promise.all([import('driver.js'), import('driver.js/dist/driver.css')]);
	const steps = stepsFor(user);
	const tour = driver({
		showProgress: true,
		animate: !matchMedia('(prefers-reduced-motion: reduce)').matches,
		smoothScroll: true,
		allowClose: true,
		overlayClickBehavior: 'none',
		stagePadding: 6,
		popoverClass: 'trioptix-tour',
		progressText: m.tour_progress({ current: '{{current}}', total: '{{total}}' }),
		nextBtnText: m.tour_next(),
		prevBtnText: m.tour_back(),
		doneBtnText: m.tour_done(),
		closeBtnLabel: m.tour_skip(),
		steps: steps.map((s) => ({
			// No element on screen: the step shows centred.
			element: targetOf(s),
			popover: {
				title: s.title(),
				description: s.body(),
				side: s.id === 'nav' ? 'right' : 'bottom',
				align: 'start'
			}
		})),
		onPopoverRender: (popover) => {
			popover.wrapper.dataset.testid = 'tour';
			if (popover.footerButtons.querySelector('[data-tour-skip]')) return;
			const skip = document.createElement('button');
			skip.type = 'button';
			skip.dataset.tourSkip = '';
			skip.className = 'trioptix-tour-skip';
			skip.textContent = m.tour_skip();
			skip.addEventListener('click', () => tour.destroy());
			popover.footer.insertBefore(skip, popover.footer.firstChild);
		},
		onDestroyed: () => {
			running = false;
			void markDone();
		}
	});
	tour.drive();
}
