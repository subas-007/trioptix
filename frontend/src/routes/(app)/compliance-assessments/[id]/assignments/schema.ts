import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

/** A new assignment (FR-ASG-01): who, and which requirements of this audit. */
export const assignmentSchema = z.object({
	assignees: z
		.array(z.string())
		.min(1, { error: () => m.asg_assignees_required() })
		.default([]),
	requirement_assessments: z
		.array(z.string())
		.min(1, { error: () => m.asg_requirements_required() })
		.default([])
});

export type AssignmentForm = z.infer<typeof assignmentSchema>;
