<script lang="ts">
	let { data } = $props();
</script>

<ul class="grid max-w-4xl grid-cols-1 gap-4 sm:grid-cols-2">
	{#each data.sections as section (section.href)}
		<li>
			<a href={section.href} class="card block h-full p-5 transition-colors hover:border-primary">
				<h2 class="text-base font-semibold text-text">{section.title}</h2>
				<p class="mt-1 text-sm text-text-muted">{section.body}</p>
			</a>
		</li>
	{/each}
</ul>
