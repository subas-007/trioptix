/**
 * Inline creation drawers (release 2, request 1): at most one is open per view.
 * Opening one closes whichever was open. The state is only ever set in the browser.
 */
export const drawers = $state<{ active: string | null }>({ active: null });

export function openDrawer(id: string): void {
	drawers.active = id;
}

export function closeDrawer(id: string): void {
	if (drawers.active === id) drawers.active = null;
}

export function toggleDrawer(id: string): void {
	drawers.active = drawers.active === id ? null : id;
}
