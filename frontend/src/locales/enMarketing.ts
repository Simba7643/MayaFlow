import {
  BarChart3,
  Bell,
  BriefcaseBusiness,
  Building2,
  Code2,
  CreditCard,
  FolderKanban,
  Globe2,
  Network,
  Sparkles,
  Users,
  Workflow,
  Wrench,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
export const productFeatures: {
  slug: string;
  title: string;
  description: string;
  icon: LucideIcon;
  details: string[];
}[] = [
  {
    slug: "crm",
    title: "Customers, connected.",
    description:
      "Keep every relationship, conversation, and opportunity in context.",
    icon: Users,
    details: [
      "Individual and company customer profiles",
      "Searchable customer history and notes",
      "Account ownership and customer portal access",
      "CSV import and export with validation",
    ],
  },
  {
    slug: "projects",
    title: "Projects that move forward.",
    description:
      "Turn plans into progress with shared projects, tasks, and clear ownership.",
    icon: FolderKanban,
    details: [
      "List, Kanban, calendar, and timeline views",
      "Task assignments, subtasks, and deadlines",
      "Milestones, project comments, and documents",
      "Priorities, budgets, and progress tracking",
    ],
  },
  {
    slug: "services",
    title: "A better service experience.",
    description: "Connect your service catalog to the people who deliver it.",
    icon: Workflow,
    details: [
      "Published service catalog",
      "Customer requests and approval workflows",
      "Team assignments and completion tracking",
      "Customer feedback in the external portal",
    ],
  },
  {
    slug: "people",
    title: "One team. Clear ownership.",
    description:
      "Give your people the right information and the right level of access.",
    icon: BriefcaseBusiness,
    details: [
      "Employee invitations and departments",
      "Built-in and custom permission roles",
      "Projects, assigned tasks, and workload",
      "Separate customer and agent access",
    ],
  },
  {
    slug: "finance",
    title: "See the business behind the work.",
    description:
      "Create quotations, issue invoices, and keep track of balances.",
    icon: CreditCard,
    details: [
      "Itemized quotations and invoices",
      "Downloadable PDF invoices",
      "Manual payment records with audit history",
      "Expenses and configurable currencies including ETB",
    ],
  },
  {
    slug: "reports",
    title: "Make informed decisions.",
    description:
      "Understand revenue, delivery, and customer activity from your actual records.",
    icon: BarChart3,
    details: [
      "Date-filtered business reporting",
      "Project status and task completion",
      "Outstanding invoices and revenue trends",
      "CSV and PDF reports",
    ],
  },
  {
    slug: "agents",
    title: "Grow through your network.",
    description:
      "Manage independent agents and referrals with clear permission boundaries.",
    icon: Network,
    details: [
      "Agent profiles and invitations",
      "Referral tracking and referral codes",
      "Commission records and approval",
      "Private agent portal and payout history",
    ],
  },
  {
    slug: "ai",
    title: "Meet your business copilot.",
    description:
      "Ask questions, summarize work, and prepare drafts with Maya AI.",
    icon: Sparkles,
    details: [
      "Permission-aware business context",
      "Project and document summaries",
      "Task drafts that require your confirmation",
      "Configurable provider and usage limits",
    ],
  },
  {
    slug: "automation",
    title: "Less follow-up. More flow.",
    description:
      "Keep updates moving through assignments, reminders, and reliable notifications.",
    icon: Zap,
    details: [
      "Assignment notifications",
      "Upcoming and overdue task reminders",
      "Trial expiration reminders",
      "Background email delivery and retry handling",
    ],
  },
  {
    slug: "notifications",
    title: "The right update, at the right time.",
    description:
      "Keep everyone informed without losing the thread of the work.",
    icon: Bell,
    details: [
      "In-app notification history",
      "Read and unread status",
      "Real-time workspace updates",
      "Email and personal notification preferences",
    ],
  },
];
export const solutions: Record<
  string,
  {
    name: string;
    title: string;
    icon: LucideIcon;
    problem: string;
    steps: string[];
  }
> = {
  "it-companies": {
    name: "IT & software companies",
    title: "Ship the work. Strengthen the relationship.",
    icon: Code2,
    problem:
      "Customer requests, project delivery, and support need one shared picture. MayaFlow helps your delivery and account teams work from the same information.",
    steps: [
      "Capture the customer and scope the project",
      "Break delivery into milestones and assigned tasks",
      "Keep service requests and customer approvals visible",
      "Invoice completed work and review performance",
    ],
  },
  "digital-agencies": {
    name: "Digital agencies",
    title: "More creative momentum. Less coordination.",
    icon: Sparkles,
    problem:
      "Bring client accounts, campaign projects, and service delivery together so the whole team knows what matters next.",
    steps: [
      "Keep client contacts and briefs in one place",
      "Plan campaign milestones and task owners",
      "Share approved project information with clients",
      "Track project budgets, invoices, and revenue",
    ],
  },
  maintenance: {
    name: "Maintenance & repair",
    title: "From first request to work completed.",
    icon: Wrench,
    problem:
      "Stop losing service requests between a customer call and the field team. Build an organized, visible path from request to invoice.",
    steps: [
      "Publish your available services",
      "Receive requests in the customer portal",
      "Assign the team and update progress",
      "Collect feedback and issue the invoice",
    ],
  },
  consulting: {
    name: "Consulting businesses",
    title: "Turn expertise into organized delivery.",
    icon: BriefcaseBusiness,
    problem:
      "Keep engagements, clients, proposals, and deliverables connected as your consulting practice grows.",
    steps: [
      "Build a complete client record",
      "Approve a clear quotation and scope",
      "Track engagement milestones and documents",
      "Review delivery and outstanding balances",
    ],
  },
  "professional-services": {
    name: "Professional services",
    title: "A reliable home for your client work.",
    icon: Building2,
    problem:
      "Create a consistent service experience across your people, projects, and customer relationships.",
    steps: [
      "Maintain a shared customer directory",
      "Organize work into projects and tasks",
      "Keep customers informed through their portal",
      "Monitor the financial health of your work",
    ],
  },
  "property-services": {
    name: "Property service companies",
    title: "Keep every request moving.",
    icon: Building2,
    problem:
      "Coordinate maintenance, service providers, and customer communication through one controlled workspace.",
    steps: [
      "Record customers and service agreements",
      "Receive and categorize service requests",
      "Assign internal teams and track completion",
      "Share documents, invoices, and progress",
    ],
  },
  "independent-professionals": {
    name: "Independent professionals",
    title: "A more organized way to work for yourself.",
    icon: Globe2,
    problem:
      "You do not need a company to get started. Give your customer relationships, projects, and daily tasks a dependable home.",
    steps: [
      "Create your personal workspace",
      "Organize clients and active projects",
      "Set the priorities and deadlines that matter",
      "Create an organization when you are ready to grow",
    ],
  },
};
export const faqs = [
  [
    "Who is MayaFlow designed for?",
    "MayaFlow is built for service businesses, agencies, consultants, IT teams, maintenance companies, and independent professionals. Individual accounts can create an organization as they grow.",
  ],
  [
    "What is included in the 30-day trial?",
    "Eligible new workspaces receive 30 days of access to the core product. Your workspace displays its trial deadline and available upgrade options. AI, email, and payment integrations depend on the services configured by the deployment operator.",
  ],
  [
    "What happens when my trial ends?",
    "Your information is preserved. Paid functionality becomes read-only until an eligible subscription is active. You can still manage your account and review your information.",
  ],
  [
    "Can customers and agents use MayaFlow?",
    "Yes. Customers and independent agents have a separate portal with access limited to the information explicitly associated with their accounts.",
  ],
  [
    "Can we use Ethiopian Birr?",
    "Yes. Workspaces support ETB, USD, and other configurable currencies. Payment provider availability depends on merchant eligibility and the integrations configured for your deployment.",
  ],
  [
    "How does Maya AI access our information?",
    "Maya AI uses only the workspace context the signed-in user is permitted to read. A configured AI provider is required. Drafted changes require your explicit confirmation.",
  ],
];
