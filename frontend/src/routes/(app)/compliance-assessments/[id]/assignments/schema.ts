import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

/** A new assignment (FR-ASG-01): who (people, teams or both), and which requirements of this audit. */
export const assignmentSchema = z
	.object({
		assignees: z.array(z.string()).default([]),
		teams: z.array(z.string()).default([]),
		requirement_assessments: z
			.array(z.string())
			.min(1, { error: () => m.asg_requirements_required() })
			.default([])
	})
	.refine((v) => v.assignees.length > 0 || v.teams.length > 0, {
		path: ['assignees'],
		error: () => m.asg_assignees_required()
	});

export type AssignmentForm = z.infer<typeof assignmentSchema>;
