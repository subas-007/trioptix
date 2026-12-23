<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	/** The one place a failure is shown (Spec §11.4): non-field errors, load failures. */
	let { messages, onretry }: { messages: string[] | string | null | undefined; onretry?: () => void } =
		$props();
	const list = $derived((Array.isArray(messages) ? messages : messages ? [messages] : []).filter(Boolean));
</script>

{#if list.length}
	<div
		role="alert"
		class="flex items-start gap-3 rounded-md border border-critical-fg/30 bg-critical-bg px-4 py-3 text-sm text-critical-fg"
	>
		<div class="flex-1">
			{#each list as text (text)}
				<p>{text}</p>
			{/each}
		</div>
		{#if onretry}
			<button type="button" class="btn-secondary h-8" onclick={onretry}>{m.retry()}</button>
		{/if}
	</div>
{/if}
