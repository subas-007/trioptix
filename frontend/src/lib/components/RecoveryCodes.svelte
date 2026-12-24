<script lang="ts">
	/** R3-1: recovery codes, shown once: copy or download them before leaving. */
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';

	let { codes }: { codes: string[] } = $props();
	const text = $derived(codes.join('\n') + '\n');
	const href = $derived(`data:text/plain;charset=utf-8,${encodeURIComponent(text)}`);

	async function copy() {
		try {
			await navigator.clipboard.writeText(text);
			toast.success(m.tf_codes_copied());
		} catch {
			toast.error(m.tf_codes_copy_failed());
		}
	}
</script>

<div class="flex flex-col gap-3" role="group" aria-labelledby="recovery-title">
	<p id="recovery-title" class="text-sm font-medium text-text">{m.tf_codes_title()}</p>
	<p class="hint">{m.tf_codes_hint()}</p>
	<ul class="grid grid-cols-2 gap-2 rounded-md border border-border bg-page p-4 font-mono text-sm text-text">
		{#each codes as code (code)}<li>{code}</li>{/each}
	</ul>
	<div class="flex flex-wrap gap-2">
		<button type="button" class="btn-secondary" onclick={copy}>{m.tf_codes_copy()}</button>
		<a class="btn-secondary" {href} download="trioptix-recovery-codes.txt">{m.tf_codes_download()}</a>
	</div>
</div>
