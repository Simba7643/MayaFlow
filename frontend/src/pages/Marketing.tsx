import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  BriefcaseBusiness,
  Building2,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Code2,
  FolderKanban,
  Globe2,
  Headphones,
  LayoutDashboard,
  ListChecks,
  LockKeyhole,
  ShieldCheck,
  Sparkles,
  Users,
  Workflow,
  Wrench,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { api, listItems, post } from "../lib/api";
import type { Collection, Plan } from "../lib/types";
import {
  Badge,
  Button,
  Empty,
  ErrorState,
  FeatureCheck,
  Loading,
  useToast,
} from "../components/UI";
import { money } from "../lib/format";
import { planPrice } from "../lib/billing";
import { PublicSupport, usePublicContent } from "../components/PublicContent";
import { productFeatures, solutions, faqs } from "../locales/enMarketing";
function Cta() {
  return (
    <section className="cta-band">
      <div className="container">
        <div>
          <div className="eyebrow">YOUR NEXT CHAPTER STARTS HERE</div>
          <h2>Bring your business together.</h2>
          <p>Start with one workspace. Build a more connected way to work.</p>
        </div>
        <Link to="/register" className="button button-primary button-lg">
          Start your 30-day free trial
          <ArrowRight size={18} />
        </Link>
      </div>
    </section>
  );
}
function FAQ() {
  const published = usePublicContent("faq");
  const additions = listItems(published.data).map((f) => [
    String(f.title),
    String(f.body),
  ]);
  const questions = [
    ...additions,
    ...faqs.filter(
      ([question]) => !additions.some(([title]) => title === question),
    ),
  ];
  return (
    <section className="section container faq-section" id="faq">
      <div>
        <div className="eyebrow">A LITTLE MORE CLARITY</div>
        <h2>
          Good questions.
          <br />
          Straightforward answers.
        </h2>
        <p>Still have something on your mind?</p>
        <Link className="text-link" to="/contact">
          Talk to our team <ArrowRight size={16} />
        </Link>
      </div>
      <div>
        {questions.map(([question, answer]) => (
          <details key={question}>
            <summary>
              {question}
              <ChevronDown size={17} />
            </summary>
            <p>{answer}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
function DashboardPreview() {
  return (
    <div
      className="product-preview"
      aria-label="Illustrative MayaFlow workspace preview"
    >
      <div className="preview-top">
        <div className="window-dots">
          <i />
          <i />
          <i />
        </div>
        <span>workspace.mayaflow · illustrative preview</span>
        <LockKeyhole size={11} />
      </div>
      <div className="preview-main">
        <aside>
          <span className="preview-brand">MayaFlow</span>
          {[
            [LayoutDashboard, "Overview"],
            [Users, "Customers"],
            [FolderKanban, "Projects"],
            [ListChecks, "Tasks"],
            [Workflow, "Services"],
            [BarChart3, "Reports"],
          ].map(([Icon, name], i) => {
            const I = Icon as LucideIcon;
            return (
              <div className={i === 0 ? "selected" : ""} key={String(name)}>
                <I size={13} />
                <span>{String(name)}</span>
              </div>
            );
          })}
          <div className="preview-ai">
            <Sparkles size={13} />
            <span>Maya AI</span>
          </div>
        </aside>
        <div className="preview-content">
          <div className="preview-heading">
            <div>
              <span className="tiny-muted">WORKSPACE OVERVIEW</span>
              <h3>A good day to move forward.</h3>
              <p>Here’s how your business is doing.</p>
            </div>
            <span className="preview-avatar">MF</span>
          </div>
          <div className="preview-kpis">
            {[
              ["Active projects", "18", "4 ready for review"],
              ["Customer relationships", "124", "All in one place"],
              ["Tasks completed", "86", "This month"],
            ].map(([name, val, detail]) => (
              <div key={name}>
                <span>{name}</span>
                <strong>{val}</strong>
                <small>{detail}</small>
              </div>
            ))}
          </div>
          <div className="preview-charts">
            <div>
              <h4>
                Business performance <Badge tone="success">This month</Badge>
              </h4>
              <div className="preview-bars">
                {[28, 44, 38, 63, 49, 72, 61, 86, 68, 90, 79, 100].map(
                  (v, i) => (
                    <div key={i}>
                      <i style={{ height: `${v}%` }} />
                      <i style={{ height: `${v * 0.65}%` }} />
                    </div>
                  ),
                )}
              </div>
              <div className="preview-chart-labels">
                <span>Week 1</span>
                <span>Week 2</span>
                <span>Week 3</span>
                <span>Week 4</span>
              </div>
            </div>
            <div>
              <h4>Project progress</h4>
              {[
                ["Website redesign", "78"],
                ["Client onboarding", "62"],
                ["Service rollout", "91"],
              ].map(([name, v]) => (
                <div className="preview-progress" key={name}>
                  <span>
                    {name}
                    <small>{v}%</small>
                  </span>
                  <div>
                    <i style={{ width: `${v}%` }} />
                  </div>
                </div>
              ))}
              <p className="preview-note">
                <CheckCircle2 size={13} /> Everything has a clear next step.
              </p>
            </div>
          </div>
          <div className="preview-projects">
            <h4>
              Projects in focus{" "}
              <span>
                View all <ChevronRight size={12} />
              </span>
            </h4>
            {[
              ["Website redesign", "In progress", "Dec 20"],
              ["Client onboarding", "In review", "Dec 22"],
            ].map(([name, status, due]) => (
              <div key={name}>
                <span>
                  <i />
                  {name}
                </span>
                <Badge>{status}</Badge>
                <span>{due}</span>
                <span className="avatar-stack">
                  <b>AK</b>
                  <b>SM</b>
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
export function HomePage() {
  const reduced = useReducedMotion();
  return (
    <>
      <section className="hero container">
        <div className="hero-copy">
          <div className="hero-label">
            <span /> ONE WORKSPACE. EVERY PART OF YOUR BUSINESS.
          </div>
          <h1>
            Great work starts
            <br />
            with <em>everything connected.</em>
          </h1>
          <p>
            Bring your customers, people, projects, and services together.
            MayaFlow gives your business the clarity to work smarter and the
            room to grow.
          </p>
          <div className="hero-actions">
            <Link to="/register" className="button button-primary button-lg">
              Start your 30-day free trial
              <ArrowRight size={18} />
            </Link>
            <Link to="/product" className="button button-secondary button-lg">
              Explore the platform
              <ArrowUpRight size={17} />
            </Link>
          </div>
          <div className="hero-assurances">
            <span>
              <Check size={14} /> 30-day core product trial
            </span>
            <span>
              <Check size={14} /> Built for teams & individuals
            </span>
            <span>
              <Check size={14} /> Your data stays yours
            </span>
          </div>
        </div>
        <motion.div
          initial={reduced ? false : { opacity: 0, y: 22 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.65, delay: 0.1 }}
          className="hero-preview-wrap"
        >
          <DashboardPreview />
          <div className="preview-caption">
            <span className="status-dot" /> A connected view of your business{" "}
            <span>Example data shown for illustration</span>
          </div>
        </motion.div>
      </section>
      <section className="audience-strip">
        <div className="container">
          <p>MADE FOR BUSINESSES THAT GET THINGS DONE</p>
          <div>
            {[
              [Code2, "IT & software"],
              [Sparkles, "Digital agencies"],
              [Wrench, "Maintenance"],
              [BriefcaseBusiness, "Consulting"],
              [Building2, "Professional services"],
            ].map(([Icon, title]) => {
              const I = Icon as LucideIcon;
              return (
                <span key={String(title)}>
                  <I size={19} />
                  {String(title)}
                </span>
              );
            })}
          </div>
        </div>
      </section>
      <section className="section container">
        <div className="section-heading">
          <div>
            <div className="eyebrow">LESS FRICTION. MORE FORWARD.</div>
            <h2>
              Your business has many moving parts.
              <br />
              Your workspace shouldn’t.
            </h2>
          </div>
          <p>
            From the first customer conversation to the final invoice, keep the
            whole story in one place.
          </p>
        </div>
        <div className="feature-grid">
          {productFeatures
            .slice(0, 6)
            .map(({ slug, title, description, icon: Icon }) => (
              <Link className="feature-card" to={`/product/${slug}`} key={slug}>
                <span className="feature-icon">
                  <Icon size={23} />
                </span>
                <h3>{title}</h3>
                <p>{description}</p>
                <span className="text-link">
                  Explore {slug === "crm" ? "customers" : slug}
                  <ArrowRight size={15} />
                </span>
              </Link>
            ))}
        </div>
      </section>
      <section className="workflow-section section">
        <div className="container workflow-grid">
          <div>
            <div className="eyebrow">FROM RELATIONSHIP TO RESULTS</div>
            <h2>
              A natural flow.
              <br />A clearer business.
            </h2>
            <p>
              Give every request an owner, every project a plan, and every
              customer a connected experience.
            </p>
            <Link to="/product" className="button button-secondary">
              See how it works
              <ArrowRight size={17} />
            </Link>
          </div>
          <div className="workflow-steps">
            {[
              [
                "01",
                "Connect your people",
                "Create a workspace, invite your team, and set the right permissions.",
                Users,
              ],
              [
                "02",
                "Organize the work",
                "Bring customers, services, projects, and tasks into one shared picture.",
                FolderKanban,
              ],
              [
                "03",
                "Move forward with confidence",
                "Track delivery, review performance, and keep your customers informed.",
                BarChart3,
              ],
            ].map(([n, title, copy, Icon]) => {
              const I = Icon as LucideIcon;
              return (
                <div key={String(n)}>
                  <span className="step-number">{String(n)}</span>
                  <div>
                    <I size={21} />
                    <h3>{String(title)}</h3>
                    <p>{String(copy)}</p>
                  </div>
                  <CheckCircle2 size={20} />
                </div>
              );
            })}
          </div>
        </div>
      </section>
      <section className="section container assurance-grid">
        <div>
          <ShieldCheck />
          <h3>Access with intention</h3>
          <p>
            Role-based permissions and separate customer and agent portals keep
            access clear.
          </p>
        </div>
        <div>
          <Globe2 />
          <h3>Ready for your context</h3>
          <p>
            Choose your workspace currency and timezone. Start on your own and
            grow into a team.
          </p>
        </div>
        <div>
          <Sparkles />
          <h3>Intelligence, on your terms</h3>
          <p>
            Connect an AI provider for summaries, questions, and drafts that
            respect your permissions.
          </p>
        </div>
      </section>
      <section className="pricing-preview section">
        <div className="container">
          <div className="section-heading">
            <div>
              <div className="eyebrow">A WORKSPACE THAT GROWS WITH YOU</div>
              <h2>Start small. Think bigger.</h2>
            </div>
            <Link to="/pricing" className="text-link">
              Explore plans & pricing
              <ArrowRight size={17} />
            </Link>
          </div>
          <PricingCards compact />
        </div>
      </section>
      <FAQ />
      <Cta />
    </>
  );
}
export function ProductPage() {
  const { slug } = useParams();
  const feature = productFeatures.find((x) => x.slug === slug);
  if (slug && !feature) return <NotFoundPage />;
  return (
    <>
      <section className="page-hero container">
        <div className="eyebrow">
          {feature
            ? "MAYAFLOW / " + feature.slug.toUpperCase()
            : "THE CONNECTED BUSINESS WORKSPACE"}
        </div>
        <h1>{feature?.title || "The whole business.\nOne shared picture."}</h1>
        <p>
          {feature?.description ||
            "Bring the people, relationships, and processes behind your business into one coherent workspace."}
        </p>
        <Link to="/register" className="button button-primary button-lg">
          Start your free trial
          <ArrowRight size={17} />
        </Link>
      </section>
      {feature ? (
        <section className="section container product-detail">
          <div className="detail-illustration">
            <feature.icon size={80} strokeWidth={1.2} />
            <h2>{feature.title}</h2>
            <span className="small-label">
              CONNECTED TO YOUR MAYAFLOW WORKSPACE
            </span>
          </div>
          <div>
            <div className="eyebrow">BUILT INTO THE WORK</div>
            <h2>Everything has a place.</h2>
            {feature.details.map((d) => (
              <FeatureCheck key={d}>{d}</FeatureCheck>
            ))}
            <p className="muted">
              Features use your organization’s records and respect your account
              permissions. External integrations require configured providers.
            </p>
          </div>
        </section>
      ) : (
        <section className="section container">
          <div className="feature-grid">
            {productFeatures.map(
              ({ slug, title, description, icon: Icon, details }) => (
                <Link
                  className="feature-card"
                  to={`/product/${slug}`}
                  key={slug}
                >
                  <span className="feature-icon">
                    <Icon size={23} />
                  </span>
                  <h3>{title}</h3>
                  <p>{description}</p>
                  <ul>
                    {details.slice(0, 2).map((d) => (
                      <li key={d}>{d}</li>
                    ))}
                  </ul>
                  <span className="text-link">
                    Learn more
                    <ArrowRight size={16} />
                  </span>
                </Link>
              ),
            )}
          </div>
        </section>
      )}
      <section className="section container">
        <div className="section-heading">
          <div>
            <div className="eyebrow">ONE ECOSYSTEM, THE RIGHT ACCESS</div>
            <h2>Built around the people in your business.</h2>
          </div>
        </div>
        <div className="four-grid">
          {[
            [
              "Your workspace",
              "People, customers, projects, services, and finance, connected.",
            ],
            [
              "Customer portal",
              "An organized place for requests, project updates, quotations, and invoices.",
            ],
            [
              "Agent portal",
              "A private view of referrals, commissions, and approved payout records.",
            ],
            [
              "Platform administration",
              "Subscription, user, and organization management with audited controls.",
            ],
          ].map(([title, copy]) => (
            <div className="panel" key={title}>
              <h3>{title}</h3>
              <p>{copy}</p>
            </div>
          ))}
        </div>
      </section>
      <Cta />
    </>
  );
}
export function SolutionsPage() {
  const { slug = "professional-services" } = useParams();
  const s = solutions[slug];
  if (!s) return <NotFoundPage />;
  return (
    <>
      <section className="page-hero container">
        <div className="eyebrow">MAYAFLOW FOR {s.name.toUpperCase()}</div>
        <h1>{s.title}</h1>
        <p>{s.problem}</p>
        <Link to="/register" className="button button-primary button-lg">
          Create your workspace
          <ArrowRight size={17} />
        </Link>
      </section>
      <section className="section container solution-body">
        <div className="solution-visual">
          <s.icon size={90} strokeWidth={1} />
          <h2>{s.name}</h2>
          <p>Relationships. Delivery. Visibility.</p>
          <span className="connected-lines">
            <Users />
            <ArrowRight />
            <FolderKanban />
            <ArrowRight />
            <CheckCircle2 />
          </span>
        </div>
        <div>
          <div className="eyebrow">A WORKFLOW THAT MAKES SENSE</div>
          <h2>
            From the first conversation
            <br />
            to the finished work.
          </h2>
          {s.steps.map((step, i) => (
            <div className="numbered-feature" key={step}>
              <span>{i + 1}</span>
              <p>{step}</p>
            </div>
          ))}
          <Link to="/product" className="text-link">
            Explore the connected platform
            <ArrowRight size={16} />
          </Link>
        </div>
      </section>
      <section className="section container">
        <h2>Clearer operations. Better customer experiences.</h2>
        <div className="three-grid">
          {[
            [
              "Clarity across your team",
              "Give everyone a shared view of priorities, ownership, and deadlines.",
            ],
            [
              "Consistent service delivery",
              "Follow the request from first contact through quotation, work, and feedback.",
            ],
            [
              "Room to grow",
              "Start with the workflows you need and add more people and services over time.",
            ],
          ].map(([t, c]) => (
            <div className="panel" key={t}>
              <CheckCircle2 className="teal" />
              <h3>{t}</h3>
              <p>{c}</p>
            </div>
          ))}
        </div>
      </section>
      <Cta />
    </>
  );
}
function PricingCards({ compact = false }: { compact?: boolean }) {
  const [annual, setAnnual] = useState(false);
  const plans = useQuery({
    queryKey: ["plans"],
    queryFn: () => api<Collection<Plan>>("/plans"),
  });
  return (
    <>
      {!compact && (
        <div className="billing-toggle" aria-label="Billing interval">
          <button
            className={!annual ? "selected" : ""}
            onClick={() => setAnnual(false)}
          >
            Monthly
          </button>
          <button
            className={annual ? "selected" : ""}
            onClick={() => setAnnual(true)}
          >
            Annual
          </button>
        </div>
      )}
      {plans.isPending ? (
        <Loading rows={3} />
      ) : plans.error ? (
        <ErrorState error={plans.error} retry={() => plans.refetch()} />
      ) : (
        <div
          className={`pricing-grid ${compact ? "pricing-grid-compact" : ""}`}
        >
          {listItems(plans.data)
            .filter(
              (p) =>
                !compact ||
                ["individual", "starter", "professional"].includes(p.slug),
            )
            .map((p) => (
              <div
                className={`pricing-card ${p.slug === "professional" ? "recommended" : ""}`}
                key={p.id}
              >
                {p.slug === "professional" && (
                  <span className="recommended-label">ROOM TO GROW</span>
                )}
                <h3>{p.name}</h3>
                <p>
                  {typeof p.description === "string" && p.description
                    ? p.description
                    : p.slug === "individual"
                      ? "For independent professionals"
                      : p.slug === "starter"
                        ? "For small teams finding their flow"
                        : p.slug === "professional"
                          ? "For growing service businesses"
                          : p.slug === "business"
                            ? "For more complex operations"
                            : "For organizations with specific needs"}
                </p>
                <div className="plan-price">
                  {planPrice(p, annual) === null ? (
                    <strong>Let’s talk</strong>
                  ) : (
                    <>
                      <strong>
                        {money(
                          annual
                            ? Number(p.annual_price) / 12
                            : p.monthly_price,
                          p.currency,
                        )}
                      </strong>
                      <span>/ month</span>
                    </>
                  )}
                </div>
                <small>
                  {planPrice(p, annual) === null
                    ? "A plan tailored to your organization"
                    : annual
                      ? `${money(p.annual_price, p.currency)} billed annually`
                      : "Billed monthly"}
                </small>
                <Link
                  to={
                    planPrice(p, annual) === null
                      ? "/contact"
                      : `/register?plan=${p.slug}`
                  }
                  className={`button ${p.slug === "professional" ? "button-primary" : "button-secondary"}`}
                >
                  {planPrice(p, annual) === null
                    ? "Contact us"
                    : "Start free trial"}
                  <ArrowRight size={15} />
                </Link>
                <div className="plan-features">
                  <FeatureCheck>
                    {p.employee_limit
                      ? `Up to ${p.employee_limit} employees`
                      : "Configurable team capacity"}
                  </FeatureCheck>
                  {(Array.isArray(p.features)
                    ? p.features
                    : Object.keys(p.features || {}).filter(
                        (k) => (p.features as Record<string, unknown>)[k],
                      )
                  ).map((f) => (
                    <FeatureCheck key={String(f)}>
                      {String(f).replaceAll("_", " ")}
                    </FeatureCheck>
                  ))}
                </div>
              </div>
            ))}
        </div>
      )}
    </>
  );
}
export function PricingPage() {
  return (
    <>
      <section className="page-hero container">
        <div className="eyebrow">
          STRAIGHTFORWARD PLANS. CONNECTED POSSIBILITIES.
        </div>
        <h1>
          Choose the space
          <br />
          your business needs.
        </h1>
        <p>
          Start with a 30-day core product trial. Choose a plan when you are
          ready, with your information preserved as your business grows.
        </p>
      </section>
      <section className="section container pricing-full">
        <PricingCards />
        <div className="pricing-footnote">
          <ShieldCheck size={18} />
          <span>
            Prices are initial configurable USD plan prices. Taxes and payment
            options depend on your deployment and merchant configuration.
          </span>
        </div>
      </section>
      <FAQ />
      <Cta />
    </>
  );
}
export function AboutPage() {
  return (
    <>
      <section className="page-hero container">
        <div className="eyebrow">WHY MAYAFLOW EXISTS</div>
        <h1>
          Good businesses deserve
          <br />a clearer way to work.
        </h1>
        <p>
          We believe the tools behind a business should make work feel
          connected, manageable, and meaningful.
        </p>
      </section>
      <section className="section container about-copy">
        <div>
          <div className="eyebrow">OUR MISSION</div>
          <h2>
            Bring the whole business
            <br />
            into focus.
          </h2>
        </div>
        <div>
          <p>
            Growing service businesses have a lot to hold together: customers,
            commitments, teams, projects, requests, and money. When that
            information is scattered, even straightforward work becomes harder
            than it needs to be.
          </p>
          <p>
            MayaFlow brings those moving parts into one shared workspace, with
            clear access for the people inside and outside your organization.
            Our aim is simple: help businesses spend less time coordinating
            tools and more time doing valuable work.
          </p>
        </div>
      </section>
      <section className="section container">
        <div className="three-grid">
          {[
            [
              "Clarity over clutter",
              "Useful information, clear ownership, and thoughtful interfaces.",
            ],
            [
              "Trust by design",
              "Access boundaries, deliberate permissions, and an audit trail for sensitive actions.",
            ],
            [
              "Growth without fragmentation",
              "A personal workspace that can grow into a connected organization.",
            ],
          ].map(([t, c]) => (
            <div className="panel" key={t}>
              <CheckCircle2 className="teal" />
              <h3>{t}</h3>
              <p>{c}</p>
            </div>
          ))}
        </div>
      </section>
      <Cta />
    </>
  );
}
const contactSchema = z.object({
  name: z.string().min(2, "Please enter your name."),
  email: z.email("Enter a valid email address."),
  company: z.string().optional(),
  message: z
    .string()
    .min(10, "Please include at least 10 characters.")
    .max(5000, "Keep your message under 5,000 characters."),
});
export function ContactPage() {
  const toast = useToast();
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof contactSchema>>({
    resolver: zodResolver(contactSchema),
  });
  return (
    <section className="section container contact-layout">
      <div>
        <div className="eyebrow">LET’S TALK</div>
        <h1>
          How can we help
          <br />
          your business flow?
        </h1>
        <p>
          Tell us what you are working on. Send a product question, request
          onboarding help, or get in touch about an enterprise workspace.
        </p>
        <PublicSupport />
        <div className="contact-points">
          <div>
            <Headphones />
            <span>
              <strong>Product & account support</strong>
              <small>Include your workspace name so we can help.</small>
            </span>
          </div>
          <div>
            <Building2 />
            <span>
              <strong>Enterprise conversations</strong>
              <small>Tell us about your team and requirements.</small>
            </span>
          </div>
          <div>
            <CircleHelp />
            <span>
              <strong>A quick answer?</strong>
              <Link to="/pricing#faq">Explore frequently asked questions</Link>
            </span>
          </div>
        </div>
      </div>
      <div className="contact-form panel">
        {done ? (
          <Empty
            title="Your message is with us"
            description="Your request has been saved. A team member can follow up using the email address you provided."
            icon={<CheckCircle2 />}
            action={
              <Button variant="secondary" onClick={() => setDone(false)}>
                Send another message
              </Button>
            }
          />
        ) : (
          <>
            <h2>Send us a message</h2>
            <p className="muted">Fields marked * are required.</p>
            <form
              onSubmit={handleSubmit(async (data) => {
                setError("");
                try {
                  await post("/contact", data);
                  setDone(true);
                  toast("Your message has been submitted.");
                } catch (e) {
                  setError((e as Error).message);
                }
              })}
              noValidate
            >
              {[
                ["name", "Full name", "Your name"],
                ["email", "Work email", "you@company.com"],
                ["company", "Company (optional)", "Company name"],
              ].map(([key, title, placeholder]) => (
                <label className="field" key={key}>
                  {title}
                  {key !== "company" && " *"}
                  <input
                    {...register(key as "name" | "email" | "company")}
                    type={key === "email" ? "email" : "text"}
                    placeholder={placeholder}
                  />
                  {errors[key as keyof typeof errors] && (
                    <span className="field-error">
                      {errors[key as keyof typeof errors]?.message}
                    </span>
                  )}
                </label>
              ))}
              <label className="field">
                How can we help? *
                <textarea
                  rows={5}
                  {...register("message")}
                  placeholder="Tell us a little about what you need…"
                />
                {errors.message && (
                  <span className="field-error">{errors.message.message}</span>
                )}
              </label>
              {error && (
                <div className="form-error" role="alert">
                  {error}
                </div>
              )}
              <Button type="submit" busy={isSubmitting}>
                Send message
                <ArrowRight size={16} />
              </Button>
              <small className="muted form-note">
                Please do not include passwords, payment details, or
                confidential customer data.
              </small>
            </form>
          </>
        )}
      </div>
    </section>
  );
}
export function LegalPage({ kind }: { kind: "privacy" | "terms" }) {
  return (
    <article className="section container legal-page">
      <div className="eyebrow">MAYAFLOW / {kind.toUpperCase()}</div>
      <h1>{kind === "privacy" ? "Privacy information" : "Service terms"}</h1>
      <div className="notice warning">
        <ShieldCheck size={20} />
        <span>
          This deployment must publish its operator’s finalized{" "}
          {kind === "privacy" ? "privacy policy" : "service terms"} before
          accepting production customers. The information below describes
          application behavior and is not a substitute for the operator’s legal
          policy.
        </span>
      </div>
      {kind === "privacy" ? (
        <>
          <h2>Information used by the application</h2>
          <p>
            MayaFlow stores account details and the business information you or
            your organization enter, including customer records, projects,
            tasks, service requests, documents, and financial records.
          </p>
          <h2>Access and external services</h2>
          <p>
            Workspace information is controlled through organization memberships
            and permissions. Configured email, payment, AI, or search providers
            may receive information needed to complete the requested operation.
            Ask your deployment operator which services are enabled and where
            data is hosted.
          </p>
          <h2>Your requests</h2>
          <p>
            Contact the organization operating this deployment for information
            about retention, data export, access, corrections, deletion, and
            applicable privacy rights.
          </p>
        </>
      ) : (
        <>
          <h2>Workspace responsibility</h2>
          <p>
            Organization owners are responsible for the people they invite, the
            permissions they assign, and the information they provide. Keep your
            credentials private and use the application only for lawful,
            authorized business work.
          </p>
          <h2>Plans and integrations</h2>
          <p>
            Plan prices, capacity, subscription status, and provider
            availability are shown in your workspace. A trial ending does not
            automatically delete your business records. The deployment operator
            must specify its commercial terms, support commitments, cancellation
            policy, and liability provisions.
          </p>
          <h2>Financial and AI features</h2>
          <p>
            Business finance features are operational tools, not a statutory
            accounting system. Review generated AI drafts and financial records
            before relying on them or sharing them with customers.
          </p>
        </>
      )}
      <Link to="/contact" className="button button-secondary">
        Contact the deployment operator
        <ArrowRight size={16} />
      </Link>
    </article>
  );
}
export function NotFoundPage() {
  return (
    <div className="not-found">
      <span className="eyebrow">404 / PAGE NOT FOUND</span>
      <h1>
        Let’s get you back
        <br />
        to a clearer path.
      </h1>
      <p>This page may have moved, or the address may be incomplete.</p>
      <Link to="/" className="button button-primary">
        Back to MayaFlow
        <ArrowRight size={16} />
      </Link>
    </div>
  );
}
