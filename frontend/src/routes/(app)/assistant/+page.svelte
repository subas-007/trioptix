<script lang="ts">
	import { tick } from 'svelte';
	import Send from '@lucide/svelte/icons/send';
	import { m } from '#lib/paraglide/messages.js';
	import { MAX_CHARS, reasonOf, sendable, type Source, type Turn } from '#lib/utils/assistant.ts';

	let { data } = $props();
	let turns = $state<Turn[]>([]);
	let question = $state('');
	let asking = $state(false);
	let log = $state<HTMLOListElement>();
	let input = $state<HTMLTextAreaElement>();

	async function ask(event: SubmitEvent) {
		event.preventDefault();
		const text = question.trim();
		if (!text || asking) return;
		turns.push({ role: 'user', content: text });
		question = '';
		asking = true;
		await scrollDown();
		try {
			const res = await fetch('/fe-api/assistant/chat/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
				body: JSON.stringify({ messages: sendable(turns) })
			});
			const json: unknown = await res.json().catch(() => null);
			if (res.ok) {
				const body = json as { reply: string; sources: Source[] };
				turns.push({ role: 'assistant', content: body.reply, sources: body.sources });
			} else {
				const reasons = reasonOf(json, m.ai_failed());
				turns.push({ role: 'assistant', content: reasons.join(' '), failed: true });
			}
		} catch {
			turns.push({ role: 'assistant', content: m.ai_failed(), failed: true });
		} finally {
			asking = false;
			await scrollDown();
			input?.focus();
		}
	}

	async function scrollDown() {
		await tick();
		log?.lastElementChild?.scrollIntoView({ block: 'nearest' });
	}

	function onKey(event: KeyboardEvent) {
		// Enter sends; Shift+Enter starts a new line.
		if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
			event.preventDefault();
			(event.currentTarget as HTMLTextAreaElement).form?.requestSubmit();
		}
	}
</script>

<div class="flex max-w-3xl flex-col gap-4">
	<p
		class="rounded-md border border-border bg-page px-4 py-3 text-sm text-text"
		data-testid="assistant-notice"
	>
		{data.status.notice}
	</p>

	{#if !data.status.available}
		<section class="card p-6" aria-labelledby="as-off">
			<h2 id="as-off" class="text-base font-semibold text-text">{m.ai_off_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">
				{data.status.can_configure ? m.ai_off_admin() : m.ai_off_body()}
			</p>
			{#if data.status.can_configure}
				<a class="btn-primary mt-4 inline-flex" href="/settings/assistant">{m.ai_settings_title()}</a>
			{/if}
		</section>
	{:else}
		<section class="card flex flex-col" aria-labelledby="as-conversation">
			<div class="flex items-center gap-3 border-b border-border px-4 py-3">
				<h2 id="as-conversation" class="flex-1 text-base font-semibold text-text">{m.ai_conversation()}</h2>
				{#if turns.length}
					<button
						type="button"
						class="btn-ghost h-8"
						disabled={asking}
						onclick={() => {
							turns = [];
						}}
					>
						{m.ai_clear()}
					</button>
				{/if}
			</div>
			{#if turns.length}
				<ol bind:this={log} class="flex max-h-[60vh] flex-col gap-3 overflow-y-auto p-4" aria-live="polite">
					{#each turns as turn, i (i)}
						<li class={['flex flex-col gap-1', turn.role === 'user' ? 'items-end' : 'items-start']}>
							<span class="text-xs text-text-muted">
								{turn.role === 'user' ? m.ai_you() : m.ai_assistant()}
							</span>
							<div
								class={[
									'max-w-[85%] rounded-lg px-3 py-2 text-sm whitespace-pre-line',
									turn.role === 'user'
										? 'bg-primary text-on-primary'
										: 'border border-border bg-page text-text',
									turn.failed && 'border-danger-fg/30 text-danger-text'
								]}
								data-testid={turn.role === 'assistant' ? 'assistant-reply' : undefined}
							>
								{turn.content}
							</div>
							{#if turn.sources?.length}
								<ul class="flex flex-wrap gap-x-3 gap-y-1 text-xs" aria-label={m.ai_sources()}>
									{#each turn.sources as source (source.id)}
										<li>
											<a class="link" href={source.link}>
												{source.ref_id ? `${source.ref_id} ` : ''}{source.name}
											</a>
										</li>
									{/each}
								</ul>
							{/if}
						</li>
					{/each}
					{#if asking}
						<li class="text-sm text-text-muted" role="status">{m.ai_thinking()}</li>
					{/if}
				</ol>
			{:else}
				<p class="px-4 py-6 text-sm text-text-muted">{m.ai_empty()}</p>
			{/if}
			<form class="flex items-end gap-2 border-t border-border p-4" onsubmit={ask}>
				<div class="flex-1">
					<label class="label" for="as-question">{m.ai_question()}</label>
					<textarea
						id="as-question"
						bind:this={input}
						bind:value={question}
						class="input h-auto min-h-16 py-2"
						rows="2"
						maxlength={MAX_CHARS}
						placeholder={m.ai_placeholder()}
						onkeydown={onKey}
						disabled={asking}></textarea>
				</div>
				<button type="submit" class="btn-primary mb-0.5" disabled={asking || !question.trim()}>
					<Send aria-hidden="true" class="size-4" />{m.ai_send()}
				</button>
			</form>
		</section>
	{/if}
</div>
