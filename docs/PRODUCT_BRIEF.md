# MASTER PRODUCT DEVELOPMENT PROMPT

# MAYAFLOW — BUSINESS OPERATIONS CLOUD

## 1. ROLE AND PROJECT OBJECTIVE

Act as a senior product architect, SaaS founder, UI/UX designer, senior full-stack engineer, database architect, cybersecurity engineer, and DevOps engineer.

Your task is to design and develop a complete, professional, production-oriented, multi-tenant SaaS application called:

**MayaFlow — Business Operations Cloud**

MayaFlow is a centralized business operations and management platform that enables individuals, small businesses, medium-sized companies, agencies, service providers, employees, independent agents, and customers to work together through one connected digital ecosystem.

This is not a simple website, landing page, dashboard template, or demonstration project.

Build a complete commercial software product with:

- A professional public marketing website.
- A secure SaaS administration portal.
- A complete company and organization workspace.
- A customer-facing portal.
- An independent agent portal.
- Subscription and billing infrastructure.
- AI-ready integrations.
- Notifications and communication.
- A scalable multi-tenant architecture.
- A production-ready backend and database.
- Responsive and accessible interfaces.

The product must be designed to support growth from a single individual account to thousands of organizations and potentially millions of users.

Do not artificially limit the number of customers, employees, organizations, projects, or records through hardcoded demo restrictions.

The application should be designed to compete in quality, usability, and technical architecture with established international SaaS products such as Odoo, Zoho, Bitrix24, Monday.com, ClickUp, and Scoro.

Do not copy their branding or interfaces. Develop a distinctive MayaFlow identity and product experience.

---

# 2. PRODUCT IDENTITY AND BRANDING

Product name: MayaFlow

Product category: Business Operations SaaS

Tagline: "Everything Your Business Needs. One Connected Workspace."

Alternative supporting message:

"Manage your people, customers, projects, services, and business operations from one intelligent platform."

Brand personality:

- Professional.
- Trustworthy.
- Intelligent.
- Modern.
- Minimalist.
- Efficient.
- International.
- Enterprise-ready.

## Logo requirements

Create an original and recognizable MayaFlow logo.

The logo should incorporate a creative abstract letter M or a flowing geometric symbol representing connected business operations, movement, collaboration, and growth.

Requirements:

- Distinctive and recognizable.
- Minimalist and modern.
- Suitable for an international software company.
- Works on both light and dark backgrounds.
- Must look good as a favicon and mobile application icon.
- Avoid generic AI-generated brain icons, excessive gradients, random circles, and overly complicated graphics.

Create:

1. Primary logo.
2. Icon-only logo.
3. Light-background version.
4. Dark-background version.
5. Favicon.

Use the same branding consistently throughout every application interface.

---

# 3. TARGET CUSTOMERS

MayaFlow should initially target service-based businesses while maintaining an architecture that can accommodate additional industries.

Initial customer categories:

1. IT and software development companies.
2. Digital marketing agencies.
3. Maintenance and repair companies.
4. Consulting businesses.
5. Professional service providers.
6. Property management service companies.
7. Independent professionals.
8. Growing small and medium-sized businesses.

The system must support both individual accounts and organization-based accounts.

An individual should be able to register without owning a company.

An organization should be able to register, create a private workspace, invite employees, assign roles, and manage customers.

Independent agents should be able to join the platform and work with participating businesses through controlled permissions.

Customers should be able to access the services and projects that an organization makes available to them.

Do not make the system dependent on one specific business industry.

---

# 4. APPLICATION ARCHITECTURE

Develop four connected applications within one coherent product ecosystem.

## A. PUBLIC WEBSITE

Suggested route: /

This is the public-facing website for marketing, customer acquisition, product discovery, registration, and subscriptions.

It must contain the following pages:

### Homepage

Create an exceptionally polished homepage.

The first screen should immediately communicate what MayaFlow does.

Include:

- Premium navigation bar.
- MayaFlow logo.
- Product dropdown.
- Solutions dropdown.
- Resources dropdown.
- Pricing.
- Login.
- Get Started CTA.
- Large hero heading.
- Supporting description.
- Primary and secondary CTA buttons.
- A high-quality animated product dashboard preview.
- Subtle background graphics.
- Trust-building sections.
- Feature highlights.
- Product workflow explanation.
- Customer categories.
- Pricing preview.
- FAQ.
- Final CTA.
- Professional footer.

Suggested hero heading:

"Run Your Entire Business From One Intelligent Workspace."

Supporting description:

"Bring your customers, employees, projects, services, and operations together. MayaFlow gives your business the tools to work smarter, stay organized, and grow."

Primary CTA: Start Your 30-Day Free Trial.

Secondary CTA: Explore the Platform.

The hero should contain a realistic representation of the actual application, not a generic illustration.

### Product page

Explain the complete MayaFlow ecosystem.

Show:

- Customer management.
- Project management.
- Employee management.
- Service management.
- Agent management.
- Financial management.
- Analytics.
- AI assistant.
- Automation.
- Notifications.

Each product feature must link to its own detailed section or page.

### Solutions page

Create dedicated solution pages for:

- IT companies.
- Digital agencies.
- Maintenance companies.
- Consulting businesses.
- Professional service providers.
- Property service companies.
- Independent professionals.

Each page should explain the customer's problems, how MayaFlow solves them, relevant workflows, and the expected business benefits.

### Pricing page

Create a functional subscription comparison page.

Use a clear pricing layout with monthly and annual billing options.

Include plan comparisons, feature availability, free-trial information, and FAQ.

### About page

Explain MayaFlow's vision, mission, values, and product philosophy.

### Contact and support page

Include a working contact form with backend submission, validation, and success/error states.

### Authentication pages

Create:

- Registration.
- Login.
- Forgot password.
- Password reset.
- Email verification.
- Invitation acceptance.

All authentication flows must connect to the real backend.

---

# 5. B. MAYAFLOW ADMINISTRATION PORTAL

Suggested route: /admin

This application is exclusively for the platform owner and authorized platform administrators.

It must be separate from the company workspace.

Create a professional administrative dashboard.

## Admin dashboard

Display:

- Total registered users.
- Total organizations.
- Active subscriptions.
- Trial accounts.
- Cancelled subscriptions.
- Monthly recurring revenue.
- Annual recurring revenue.
- Total transactions.
- Failed payments.
- New registrations.
- Platform usage.
- Active users.
- Recent activity.

Include date filters, graphs, and analytics.

## Organization management

Allow platform administrators to:

- View all registered organizations.
- Search and filter organizations.
- View organization details.
- Review subscription status.
- Suspend or reactivate accounts according to policy.
- View account registration dates.
- Monitor usage.
- Handle customer support issues.

Platform administrators must not casually access private customer business content. Any exceptional support access must be permission-controlled, audited, and disclosed appropriately.

## User management

Include:

- User directory.
- User search.
- Account status.
- Registration date.
- Organization association.
- Role information.
- Account suspension.
- Account restoration.
- Account security information.

## Subscription management

Manage:

- Subscription plans.
- Pricing.
- Trial duration.
- Active subscriptions.
- Renewals.
- Upgrades.
- Downgrades.
- Cancellations.
- Failed payments.
- Refund records.

## Platform content management

Allow administrators to manage:

- Homepage announcements.
- Platform notifications.
- Public FAQs.
- Support information.
- Promotional announcements.
- Product updates.

## Admin analytics

Provide business-level reports showing:

- Revenue trends.
- Customer acquisition.
- Subscription conversion.
- Churn.
- Organization growth.
- Feature adoption.
- Trial-to-paid conversion.
- Payment success rates.

## Audit logs

Record sensitive administrative actions, including:

- Account suspensions.
- Subscription modifications.
- Permission changes.
- Administrative access.
- Configuration changes.

---

# 6. C. MAYAFLOW COMPANY WORKSPACE

Suggested route: /workspace

This is the central application and the most important component of MayaFlow.

Every registered organization must have its own private workspace.

An organization owner should be able to invite employees and configure how the organization operates.

## Main dashboard

Design a sophisticated, clean, data-rich dashboard.

Include:

- Welcome message.
- Organization name.
- Current subscription.
- Total customers.
- Active projects.
- Pending tasks.
- Completed tasks.
- Active employees.
- Open service requests.
- Outstanding invoices.
- Revenue summaries.
- Recent activity.
- Upcoming deadlines.
- Notifications.

Provide useful date filters.

Dashboard information must be retrieved from the actual database.

Do not display fabricated statistics in production.

## 6.1 Organization management

Allow organization owners to:

- Create an organization.
- Edit organization information.
- Upload a company logo.
- Configure business information.
- Set country and timezone.
- Configure currency.
- Configure language.
- Manage departments.
- Manage business settings.
- Invite organization administrators.

An individual account should also be able to create an organization later without registering a new account.

## 6.2 Employee and workforce management

Create a complete employee management module.

Features:

- Invite employees through email.
- Accept invitations.
- Create employee profiles.
- Assign roles.
- Assign departments.
- Activate and deactivate accounts.
- View employee activity.
- Assign tasks.
- Monitor workload.
- View assigned projects.

Implement role-based access control.

Suggested roles:

- Organization Owner.
- Organization Administrator.
- Manager.
- Employee.
- Finance Officer.
- Sales Agent.
- Support Agent.
- Custom roles.

Allow authorized administrators to create additional roles and configure permissions.

## 6.3 Customer relationship management (CRM)

Develop a fully functional CRM module.

Features:

- Create customer records.
- Edit customer records.
- Delete or archive records according to retention rules.
- Customer profiles.
- Contact information.
- Company information.
- Customer categories.
- Customer status.
- Customer history.
- Interaction records.
- Notes.
- Assigned account manager.
- Customer search.
- Filtering.
- Sorting.
- CSV import and export.
- Customer activity history.

Support both individual and company customers.

## 6.4 Project management

Create a complete project management module.

Features:

- Create projects.
- Edit projects.
- Archive projects.
- Project descriptions.
- Project owners.
- Assigned employees.
- Customer association.
- Start dates.
- Deadlines.
- Priority.
- Budget.
- Status.
- Milestones.
- Progress tracking.
- Attachments.
- Project comments.
- Activity history.

Include different project views:

- List view.
- Kanban board.
- Calendar view.
- Timeline view.

All views must represent the same underlying project data.

## 6.5 Task management

Features:

- Create tasks.
- Assign tasks.
- Set priorities.
- Set deadlines.
- Add descriptions.
- Add attachments.
- Add comments.
- Track completion.
- Track overdue tasks.
- Create subtasks.
- Associate tasks with projects.
- Notify assigned employees.

Implement drag-and-drop Kanban functionality.

## 6.6 Service management

This module should be particularly strong.

Allow organizations to create and publish service offerings.

Examples:

- Software development.
- Website development.
- Technical support.
- Computer maintenance.
- Electrical maintenance.
- Consulting.
- Professional services.

Features:

- Service catalog.
- Service descriptions.
- Service pricing.
- Service availability.
- Customer requests.
- Request status.
- Quotation generation.
- Approval workflow.
- Employee assignment.
- Completion tracking.
- Customer feedback.

A customer should be able to request a service without accessing the company's private workspace.

## 6.7 Agent and referral management

Develop an independent agent system.

Organizations should be able to invite agents or accept agent applications.

Features:

- Agent profiles.
- Agent registration.
- Agent invitations.
- Referral tracking.
- Referral codes.
- Customer referrals.
- Commission rules.
- Commission records.
- Commission approval.
- Payout status.
- Agent performance reports.

An agent must only see the referrals, customers, commissions, and business information they are authorized to access.

Do not automatically distribute commissions without an approved business rule and verified payment workflow.

## 6.8 Financial management

Create a lightweight business finance module, not a replacement for a full statutory accounting system.

Features:

- Customer invoices.
- Invoice numbering.
- Quotation generation.
- Payment records.
- Outstanding balances.
- Expense records.
- Revenue summaries.
- Transaction history.
- Payment status.
- Downloadable PDF invoices.
- Exportable financial reports.

Support ETB and configurable international currencies.

Use decimal-safe financial calculations.

Never treat a payment as successful based only on a frontend confirmation.

## 6.9 Reports and analytics

Create interactive business reporting.

Reports should include:

- Customer acquisition.
- Revenue trends.
- Project performance.
- Employee productivity.
- Task completion.
- Service request performance.
- Agent referrals.
- Outstanding invoices.
- Business growth.

Support:

- Date filtering.
- Charts.
- Tables.
- CSV export.
- PDF reports.

---

# 7. D. MAYAFLOW CUSTOMER AND AGENT PORTAL

Suggested route: /portal

Build a separate external-facing portal.

Customers and agents should not be given access to the internal company dashboard.

## Customer portal

Customers should be able to:

- Register or accept an invitation.
- Log in.
- View associated organizations.
- View their projects.
- Submit service requests.
- View request progress.
- Review quotations.
- Approve or reject quotations.
- View invoices.
- View payment status.
- Communicate with authorized company representatives.
- Download permitted documents.
- Submit feedback.
- Receive notifications.

A customer must only see information explicitly associated with their account and authorized organization.

## Agent portal

Agents should be able to:

- Register.
- Create a profile.
- Apply to participate in an organization.
- Accept invitations.
- View assigned organizations.
- Generate referral links or codes.
- Register potential customers.
- Track referrals.
- View commission records.
- View approved payouts.
- Receive notifications.

Agents must never have unrestricted access to organization financial records, employees, or other agents' private information.

---

# 8. SUBSCRIPTION AND MONETIZATION SYSTEM

MayaFlow is a commercial subscription-based SaaS.

Implement a real subscription architecture.

## Free trial

Every eligible new organization receives a 30-day free trial.

During the trial:

- Provide access to the complete core product.
- Display trial expiration information.
- Notify the owner before expiration.
- Display upgrade options.
- Allow subscription selection.
- Preserve data if the trial expires.

After 30 days, paid access is required to continue using paid functionality.

Do not silently delete customer information after a trial expires.

Provide a clear read-only or account-management experience where appropriate until payment is restored.

## Proposed subscription plans

Create the following initial plans as configurable database records.

### Individual — $5/month

For independent professionals.

Includes:

- Personal workspace.
- Customer management.
- Basic tasks.
- Project management.
- Basic reports.
- Limited AI usage.

### Starter — $15/month

For small businesses.

Includes:

- One organization.
- Up to 5 employees.
- Customer management.
- Projects and tasks.
- Service requests.
- Basic financial management.
- Standard reports.

### Professional — $39/month

For growing companies.

Includes:

- Up to 20 employees.
- Multiple departments.
- Advanced CRM.
- Agent management.
- Advanced reports.
- Automation.
- AI assistant.
- Increased storage.

### Business — $99/month

For larger organizations.

Includes:

- Up to 50 employees.
- Advanced permissions.
- Advanced analytics.
- Custom workflows.
- Extended AI usage.
- Priority support.
- Advanced integrations.

### Enterprise — Custom pricing

For large organizations.

Includes:

- Custom user capacity.
- Custom integrations.
- Advanced administration.
- Enhanced security options.
- Dedicated onboarding.
- Service-level agreements where contracted.

All prices and limits must be configurable from the admin portal.

The proposed prices are initial configuration values, not fixed international or Ethiopian market prices.

Support:

- Monthly billing.
- Annual billing.
- Subscription upgrades.
- Subscription downgrades.
- Cancellation.
- Renewal.
- Trial conversion.
- Failed payment handling.
- Invoice history.
- Payment receipts.

Implement a payment provider abstraction so providers can be integrated without rewriting the billing system.

Investigate and support suitable Ethiopian payment integrations, such as Chapa and Telebirr where supported and contractually available, alongside international providers where eligible.

Never pretend that a payment gateway is operational without valid credentials, merchant onboarding, and verified callbacks.

---

# 9. ARTIFICIAL INTELLIGENCE ECOSYSTEM

AI should be an integrated capability, not a decorative chatbot.

Create a centralized AI integration layer.

All AI providers must be configurable through secure backend environment variables.

Do not expose API keys in the frontend.

Prepare the architecture for providers such as OpenAI and other compatible AI APIs.

## 9.1 Maya AI Assistant

Create an AI assistant accessible from the workspace.

It should support:

- Natural-language conversations.
- Business-related questions.
- Customer information retrieval with permission checks.
- Project summaries.
- Task summaries.
- Report explanations.
- Business recommendations.
- Drafting professional responses.
- Creating draft tasks.
- Summarizing business documents.

Example requests:

"Show me all overdue projects."

"Summarize our customer activity this month."

"Which tasks are overdue?"

"Prepare a weekly business performance report."

"Draft a response to this customer."

AI must respect the logged-in user's organization, permissions, and data-access boundaries.

Actions that modify records must require explicit user confirmation.

## 9.2 Business research assistant

Create an AI research feature that can help users research:

- Industry developments.
- Competitors.
- Market opportunities.
- Business trends.
- Relevant company news.
- Customer research.

When external research is requested, use a configurable search API or research provider.

Provide source references where possible.

Do not fabricate news, research, or citations.

## 9.3 Company intelligence and news feed

Create a personalized news feed based on the organization's industry and interests.

Features:

- Industry selection.
- Topic preferences.
- Relevant news.
- Company-related announcements.
- AI-generated summaries.
- Source links.
- Save articles.
- Notification preferences.

Use a real news/search integration when configured.

If no provider is configured, show a clear unavailable state rather than invented live news.

## 9.4 AI document assistant

Allow authorized users to upload supported business documents.

Prepare AI capabilities for:

- Document summarization.
- Information extraction.
- Report drafting.
- Contract review assistance.
- Proposal drafting.
- Meeting summaries.

Implement file validation, secure storage, access control, and upload limits.

## 9.5 AI implementation requirements

Create a provider-independent architecture.

Include:

- AI provider interface.
- Model configuration.
- API key management through environment variables.
- Usage tracking.
- Organization-level AI limits.
- Request logging without unnecessarily retaining sensitive prompts.
- Rate limiting.
- Error handling.
- Token and cost monitoring.

The application must remain functional when AI providers are unavailable.

---

# 10. NOTIFICATIONS AND COMMUNICATION

Develop a centralized notification system.

Support:

- In-app notifications.
- Email notifications.
- Real-time notifications.
- Browser push notifications where supported.
- Notification preferences.

Examples:

- New customer request.
- New project assignment.
- Task deadline approaching.
- Task overdue.
- Employee invitation.
- New customer message.
- Invoice generated.
- Payment confirmed.
- Subscription expiring.
- Subscription renewed.
- Agent referral approved.

Use WebSockets for real-time in-app updates.

Use a reliable background job system for emails and scheduled notifications.

Implement read/unread status and notification history.

Do not send unnecessary or duplicate notifications.

---

# 11. UI/UX AND VISUAL DESIGN REQUIREMENTS

This is a critical requirement.

The design must look like a professionally designed international SaaS product.

Avoid the generic appearance of automatically generated AI websites.

Do not create excessive gradients, giant rounded cards, oversized headings, random floating circles, or unnecessary animations.

The visual experience should communicate quality, clarity, and confidence.

## Design direction

Use:

- Modern enterprise SaaS design.
- Clean typography.
- Strong visual hierarchy.
- Consistent spacing.
- Precise alignment.
- Restrained use of color.
- High-quality icons.
- Professional data visualization.
- Clear navigation.
- Consistent component design.

Suggested color palette:

the color graphics have to be attractive expert professionaly and matching animation and graphics

Use colors consistently and define design tokens.

Provide both light and dark themes.

## Typography

Use a professional, readable font such as Inter or Geist.

Typography must have consistent heading levels, readable body text, and clear metadata.

## Sidebar

The main workspace should use a professional collapsible sidebar.

Suggested navigation:

- Overview
- Customers
- Projects
- Tasks
- Services
- Employees
- Agents
- Finance
- Reports
- AI Assistant
- News & Intelligence
- Notifications
- Settings

Display only the modules the user has permission to access.

Use clear icons and active navigation indicators.

## Dashboard design

Avoid clutter.

Prioritize important information.

Use meaningful charts and compact KPI cards.

Use data tables with:

- Search.
- Sorting.
- Filters.
- Pagination.
- Column management where useful.
- Export actions.

Provide loading skeletons, empty states, error states, and success feedback.

## Responsive design

The entire product must work on:

- Desktop.
- Laptop.
- Tablet.
- Mobile phones.

Mobile navigation must be thoughtfully designed.

Avoid horizontal overflow and broken tables.

Support touch interactions.

---

# 12. ANIMATION AND INTERACTION DESIGN

Animations should improve usability rather than exist for decoration.

Use a lightweight motion system such as Framer Motion or an equivalent React animation library.

Include:

- Smooth page transitions.
- Subtle hover effects.
- Sidebar transitions.
- Dropdown animations.
- Modal transitions.
- Loading animations.
- Button feedback.
- Toast notifications.
- Chart transitions.
- Skeleton loading.
- Smooth scrolling.
- Small interaction feedback.

Use restrained entrance animations on the marketing website.

The public homepage may include a subtle animated dashboard preview and product interaction demonstration.

Avoid:

- Excessive parallax.
- Heavy animated backgrounds.
- Constantly moving elements.
- Slow page transitions.
- Animations that delay user actions.
- Unnecessary 3D effects.

Respect reduced-motion accessibility settings.

Prioritize performance.

---

# 13. FUNCTIONALITY REQUIREMENTS

This is one of the most important requirements.

Every visible interactive element must have a real and defined function.

Do not create decorative buttons pretending to be functional.

Every:

- Navigation item.
- Tab.
- Dropdown.
- Modal.
- Form.
- Search field.
- Filter.
- Button.
- Table action.
- Chart filter.
- Notification.
- Settings option.
- Subscription action.

Must either perform its intended operation or clearly indicate that a feature is not yet enabled.

Implement real CRUD operations:

Create, Read, Update, and Delete.

Use proper confirmation for destructive operations.

Use meaningful validation messages.

Implement loading, success, and error states.

Do not use browser alerts as the primary interface for normal application interactions.

Use professional dialogs, confirmation modals, and toast notifications.

Do not leave unfinished placeholder links or dead-end pages.

If an integration requires external credentials, provide an integration settings page and a clear configuration status.

---

# 14. TECHNICAL ARCHITECTURE

Use the following preferred stack.

## Frontend

- React.
- Vite.
- TypeScript.
- Tailwind CSS.
- React Router.
- TanStack Query.
- React Hook Form.
- Zod.
- Recharts.
- Framer Motion.
- Lucide React icons.

Use reusable components and a consistent design system.

Do not put the entire application inside one enormous component.

Separate pages, layouts, modules, hooks, services, types, and shared UI components.

## Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic.
- PostgreSQL.
- Redis.
- WebSockets.
- Background workers.

Implement a modular backend architecture.

Separate:

- Authentication.
- Users.
- Organizations.
- Memberships.
- Permissions.
- Customers.
- Projects.
- Tasks.
- Services.
- Agents.
- Finance.
- Subscriptions.
- AI.
- Notifications.
- Reports.
- Administration.

Use REST APIs with consistent response formats.

Document APIs through OpenAPI/Swagger.

## Database

Use PostgreSQL.

Design normalized relational schemas.

Core tables should include:

- users
- organizations
- organization_members
- roles
- permissions
- role_permissions
- invitations
- customers
- customer_contacts
- projects
- project_members
- tasks
- subtasks
- services
- service_requests
- quotations
- agents
- referrals
- commissions
- invoices
- invoice_items
- payments
- expenses
- subscriptions
- subscription_plans
- notifications
- activity_logs
- documents
- ai_usage
- audit_logs

Add appropriate foreign keys, indexes, constraints, timestamps, and soft-delete policies where appropriate.

Every organization-owned record must have a secure organization association.

Implement tenant isolation on the backend and, where appropriate, PostgreSQL Row-Level Security.

Never rely on frontend filtering as a security mechanism.

---

# 15. SECURITY REQUIREMENTS

Build security into the application from the beginning.

Implement:

- Secure authentication.
- Password hashing using Argon2id or an equivalent secure algorithm.
- Secure session management.
- Appropriate CSRF protection.
- Role-based authorization.
- Organization-level authorization.
- Tenant isolation.
- Input validation.
- Output encoding.
- SQL injection protection.
- Rate limiting.
- Secure file uploads.
- Login abuse protection.
- Password reset security.
- Email verification.
- Audit logging.
- Secure HTTP headers.
- Secrets management.
- HTTPS in production.
- Database backup procedures.

Do not store plaintext passwords.

Do not expose API secrets.

Do not trust client-supplied organization IDs or role names.

Validate all permissions on the server.

Include security tests for cross-organization data access.

---

# 16. INTERNATIONALIZATION AND LOCALIZATION

MayaFlow should be international from its architecture.

Initially support:

- English interface.
- Amharic-ready localization.
- Ethiopian Birr (ETB).
- USD.
- Configurable currencies.
- Configurable timezone.
- Localized dates and number formatting.

Keep translations outside application components.

Do not hardcode currencies or date formats throughout the codebase.

Design the architecture to support additional languages and countries.

---

# 17. DEPLOYMENT AND DEVOPS

Prepare the application for real deployment.

Use Docker and Docker Compose for development and deployment consistency.

Provide:

- Frontend Docker configuration.
- Backend Docker configuration.
- PostgreSQL configuration.
- Redis configuration.
- Environment variable examples.
- Database migration commands.
- Production build commands.
- Health-check endpoints.
- Logging.
- Error monitoring integration points.
- Backup and recovery documentation.
- Deployment instructions.

Prepare for deployment on a VPS using a reverse proxy such as Nginx or Caddy.

Support separate development, staging, and production environments.

Use secure environment variables.

Never commit real API keys, passwords, or production credentials.

Provide a production deployment guide.

Suggested architecture:

- app.mayaflow\.com — company workspace.
- admin.mayaflow\.com — platform administration.
- portal.mayaflow\.com — customer and agent portal.
- mayaflow\.com — public website.
- api.mayaflow\.com — backend API.

The application should also support a unified-domain deployment if necessary.

Do not require four separate servers.

Use a shared, centralized backend and database with proper routing and authorization.

---

# 18. TESTING REQUIREMENTS

Create actual automated tests.

Frontend:

- Component tests.
- Form validation tests.
- Navigation tests.
- Authentication interface tests.

Backend:

- Authentication tests.
- API tests.
- Database tests.
- Permission tests.
- Organization isolation tests.
- Subscription tests.
- Payment webhook tests.

End-to-end:

- Registration.
- Organization creation.
- Employee invitation.
- Customer creation.
- Project creation.
- Task assignment.
- Customer service request.
- Subscription upgrade.
- Access restriction after trial expiration.

Test mobile responsiveness.

Test important workflows using realistic data.

Do not claim the application is production-ready simply because it compiles.

---

# 19. DEMO AND SEED DATA

Provide realistic development seed data.

Include:

- One platform administrator.
- Two sample organizations.
- Organization owners.
- Managers.
- Employees.
- Customers.
- Agents.
- Projects.
- Tasks.
- Services.
- Invoices.
- Notifications.

Use clearly identified development demo accounts.

Never use demo credentials in production.

Never display sample data as actual customer data.

Provide a command to create an initial secure platform administrator.

---

# 20. CODE QUALITY AND DEVELOPMENT RULES

Follow these principles:

1. Write maintainable, modular code.
2. Use TypeScript types properly.
3. Use reusable components.
4. Keep frontend and backend concerns separate.
5. Use database migrations.
6. Avoid duplicated business logic.
7. Implement real API integration.
8. Use proper error handling.
9. Document important architecture decisions.
10. Avoid hardcoded business data.
11. Do not build fake integrations.
12. Do not leave broken routes.
13. Do not introduce unnecessary dependencies.
14. Use environment variables for configuration.
15. Keep the application performant.

Do not replace real backend functionality with localStorage.

Do not use static mock arrays as the production data source.

Do not generate a frontend-only prototype and call it a complete SaaS.

---

# 21. REQUIRED PROJECT DELIVERABLES

Create a complete project with a clear folder structure.

Provide:

1. Public MayaFlow website.
2. Admin portal.
3. Organization workspace.
4. Customer portal.
5. Agent portal.
6. React frontend.
7. FastAPI backend.
8. PostgreSQL schema and migrations.
9. Authentication and authorization.
10. Subscription infrastructure.
11. AI integration layer.
12. Notification infrastructure.
13. API documentation.
14. Docker configuration.
15. Automated tests.
16. Seed data.
17. Environment example file.
18. Installation documentation.
19. Production deployment documentation.
20. Security and backup documentation.

Include a README explaining how to run the entire system locally.

---

# 22. EXECUTION STRATEGY

Do not attempt to produce a giant untested codebase in one step.

Develop the application in structured phases.

### Phase 1: Foundation and design

- Establish brand identity.
- Build design system.
- Build public website.
- Build responsive navigation.
- Build authentication interfaces.
- Define application architecture.

### Phase 2: Backend foundation

- Set up FastAPI.
- Configure PostgreSQL.
- Implement authentication.
- Implement organizations.
- Implement memberships.
- Implement permissions.
- Implement tenant isolation.

### Phase 3: Core workspace

- Build dashboards.
- Build customer management.
- Build employee management.
- Build projects.
- Build tasks.
- Build service management.

### Phase 4: External portals

- Build customer portal.
- Build agent portal.
- Implement invitations.
- Implement referral management.

### Phase 5: Monetization

- Build subscription plans.
- Implement 30-day trials.
- Implement billing.
- Integrate payment providers.
- Implement usage limits.

### Phase 6: Advanced capabilities

- Implement AI assistant.
- Implement business research.
- Implement company news.
- Implement notifications.
- Implement analytics.
- Implement reporting.

### Phase 7: Testing and deployment

- Run automated tests.
- Fix bugs.
- Perform security testing.
- Test tenant isolation.
- Optimize performance.
- Prepare production configuration.
- Document deployment.

At the end of every phase, verify that the functionality works before proceeding.

If development is interrupted by context or token limits, maintain a project progress document identifying completed work, outstanding tasks, decisions, and next implementation steps.

---

# 23. FINAL QUALITY STANDARD

The final result must feel like a genuine commercial SaaS product built by a professional software company.

The website must be visually attractive without becoming visually heavy.

The interface must be efficient, consistent, responsive, and intuitive.

The product must support actual business workflows rather than merely presenting impressive dashboards.

Every visible interaction must work.

Every protected resource must be secured.

Every major business module must connect to the backend.

The subscription system must be designed for real monetization.

AI must be ready for real provider integration.

The platform must be deployable using documented configuration and valid external service credentials.

Prioritize functionality, reliability, security, scalability, and user experience over unnecessary visual complexity.

**The ultimate objective is to deliver MayaFlow as a real, commercially viable, production-oriented Business Operations Cloud that can acquire customers, serve organizations, charge subscriptions, and grow into an international SaaS business website  final result of you is ended ready to deploy zipped source code .**

Start by establishing the architecture, design system, and project structure. Then implement each phase systematically. Do not stop after producing a homepage or dashboard mockup. finish full every page every click avey link of the pages and tabs ... for totally real world use ..then zipped the result in one folder of source code
