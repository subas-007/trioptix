/** One icon per sidebar link (Lucide, already a dependency). A link with no entry shows a dot. */
import type { Component } from 'svelte';
import Activity from '@lucide/svelte/icons/activity';
import MessagesSquare from '@lucide/svelte/icons/messages-square';
import BookCheck from '@lucide/svelte/icons/book-check';
import BookOpen from '@lucide/svelte/icons/book-open';
import Cable from '@lucide/svelte/icons/cable';
import ClipboardList from '@lucide/svelte/icons/clipboard-list';
import ClipboardPen from '@lucide/svelte/icons/clipboard-pen';
import FileSearch from '@lucide/svelte/icons/file-search';
import Handshake from '@lucide/svelte/icons/handshake';
import Building from '@lucide/svelte/icons/building';
import Bug from '@lucide/svelte/icons/bug';
import PackageCheck from '@lucide/svelte/icons/package-check';
import Radar from '@lucide/svelte/icons/radar';
import CircleQuestionMark from '@lucide/svelte/icons/circle-question-mark';
import ClipboardCheck from '@lucide/svelte/icons/clipboard-check';
import Crosshair from '@lucide/svelte/icons/crosshair';
import FileCheck from '@lucide/svelte/icons/file-check';
import FolderTree from '@lucide/svelte/icons/folder-tree';
import Gauge from '@lucide/svelte/icons/gauge';
import Hourglass from '@lucide/svelte/icons/hourglass';
import Route from '@lucide/svelte/icons/route';
import FormInput from '@lucide/svelte/icons/text-cursor-input';
import Grid3x3 from '@lucide/svelte/icons/grid-3x3';
import KeyRound from '@lucide/svelte/icons/key-round';
import LayoutDashboard from '@lucide/svelte/icons/layout-dashboard';
import Library from '@lucide/svelte/icons/library';
import ListChecks from '@lucide/svelte/icons/list-checks';
import ListTodo from '@lucide/svelte/icons/list-todo';
import Server from '@lucide/svelte/icons/server';
import ShieldCheck from '@lucide/svelte/icons/shield-check';
import Target from '@lucide/svelte/icons/target';
import TriangleExclamationPoint from '@lucide/svelte/icons/triangle-exclamation-point';
import User from '@lucide/svelte/icons/user';
import UserCheck from '@lucide/svelte/icons/user-check';
import Users from '@lucide/svelte/icons/users';
import Bot from '@lucide/svelte/icons/bot';
import LogIn from '@lucide/svelte/icons/log-in';
import MailPlus from '@lucide/svelte/icons/mail-plus';
import ScrollText from '@lucide/svelte/icons/scroll-text';
import Settings from '@lucide/svelte/icons/settings';
import Tags from '@lucide/svelte/icons/tags';
import ToggleRight from '@lucide/svelte/icons/toggle-right';
import UsersRound from '@lucide/svelte/icons/users-round';
import Webhook from '@lucide/svelte/icons/webhook';

export const NAV_ICONS: Record<string, Component> = {
	'/analytics': LayoutDashboard,
	'/metrics': Activity,
	'/assistant': MessagesSquare,
	'/my-assignments': ListChecks,
	'/compliance-assessments': ClipboardCheck,
	'/requirement-assignments': ListTodo,
	'/evidences': FileCheck,
	'/risk-assessments': Gauge,
	'/risk-scenarios': TriangleExclamationPoint,
	'/business-impact-analyses': Hourglass,
	'/ebios-studies': Route,
	'/vulnerabilities': Bug,
	'/patches': PackageCheck,
	'/threat-intel': Radar,
	'/integrations': Cable,
	'/third-party': Handshake,
	'/vendors': Building,
	'/vendor-reviews': ClipboardList,
	'/vendor-findings': FileSearch,
	'/questionnaires': ClipboardPen,
	'/applied-controls': ShieldCheck,
	'/assets': Server,
	'/libraries': Library,
	'/frameworks': BookOpen,
	'/reference-controls': BookCheck,
	'/threats': Crosshair,
	'/risk-matrices': Grid3x3,
	'/folders': FolderTree,
	'/perimeters': Target,
	'/users': User,
	'/user-groups': Users,
	'/role-assignments': UserCheck,
	'/roles': KeyRound,
	'/filtering-labels': Tags,
	'/teams': UsersRound,
	'/settings/invitations': MailPlus,
	'/settings/sign-in': LogIn,
	'/settings/general': Settings,
	'/settings/feature-flags': ToggleRight,
	'/form-customizer': FormInput,
	'/settings/assistant': Bot,
	'/settings/webhooks': Webhook,
	'/audit-log': ScrollText,
	'/help': CircleQuestionMark
};
