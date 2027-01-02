<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	/**
	 * The one place a failure is shown (Spec §11.4): non-field errors, load failures. Retry says it is
	 * working while it runs, and when the same failure comes back it says so with the time, so a
	 * retry that failed again is never mistaken for one that did nothing (the new text is announced).
	 */
	let { messages, onretry }: { messages: string[] | string | null | undefined; onretry?: () => unknown } =
		$props();
	const list = $derived((Array.isArray(messages) ? messages : messages ? [messages] : []).filter(Boolean));

	let retrying = $state(false);
	let lastTried = $state<string | null>(null);
	// A retry that worked empties the banner: a later failure starts fresh.
	$effect(() => {
		if (!list.length) lastTried = null;
	});

	async function retry() {
		if (!onretry || retrying) return;
		retrying = true;
		try {
			await onretry();
		} finally {
			retrying = false;
			// Still on screen after the retry: it failed again.
			lastTried = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
		}
	}
</script>

{#if list.length}
	<div
		role="alert"
		class="flex items-start gap-3 rounded-md border border-danger-fg/30 bg-danger-bg px-4 py-3 text-sm text-danger-fg"
	>
		<div class="flex-1">
			{#each list as text (text)}
				<p>{text}</p>
			{/each}
			{#if lastTried && !retrying}
				<p class="mt-1">{m.retry_still_failing({ time: lastTried })}</p>
			{/if}
		</div>
		{#if onretry}
			<button
				type="button"
				class="btn-secondary h-8"
				disabled={retrying}
				aria-busy={retrying}
				onclick={retry}
			>
				{retrying ? m.retrying() : m.retry()}
			</button>
		{/if}
	</div>
{/if}
