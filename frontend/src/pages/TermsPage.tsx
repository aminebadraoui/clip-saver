// DRAFT, NOT YET REVIEWED by a lawyer. Not legal advice. Owner must review and fill
// the placeholders in @/legal before publishing.
import { LegalLayout } from '@/components/LegalLayout';
import { PRODUCT_NAME, SUPPORT_EMAIL, LEGAL_ENTITY_NAME, LEGAL_ADDRESS, GOVERNING_LAW, PRO_PLAN, LEGAL_LAST_UPDATED } from '@/legal';

const H = ({ children }: { children: React.ReactNode }) => <h2 className="text-2xl font-semibold mb-3">{children}</h2>;

export const TermsPage = () => (
    <LegalLayout title="Terms of Service">
        <p className="text-sm text-muted-foreground">Draft, not yet reviewed. Last updated: {LEGAL_LAST_UPDATED}</p>
        <section>
            <H>1. Agreement</H>
            <p>These Terms govern your use of {PRODUCT_NAME} ("the Service"), operated by {LEGAL_ENTITY_NAME}, {LEGAL_ADDRESS}. By creating an account or using the Service you agree to these Terms.</p>
        </section>
        <section>
            <H>2. Your account</H>
            <p>You are responsible for your account credentials and for activity under your account. Provide accurate information and keep your password secure.</p>
        </section>
        <section>
            <H>3. Subscription and billing</H>
            <p>Paid access to the Service is the {PRO_PLAN.name} plan at {PRO_PLAN.price}{PRO_PLAN.interval}, billed through our payment processor (Stripe). The subscription renews automatically until you cancel. Cancel any time from your account; access continues until the end of the paid period. Contact {SUPPORT_EMAIL} for billing questions.</p>
        </section>
        <section>
            <H>4. Acceptable use</H>
            <p>Do not misuse the Service, attempt to disrupt or reverse engineer it, or use it to violate the law or third-party rights, including the terms of services such as YouTube whose content you bookmark.</p>
        </section>
        <section>
            <H>5. Your content</H>
            <p>You keep ownership of the content you save or create. You grant us the limited right to store and process it to operate the Service. AI-generated output may be inaccurate; review it before use.</p>
        </section>
        <section>
            <H>6. Disclaimer and liability</H>
            <p>The Service is provided "as is" without warranties. To the extent permitted by law, we are not liable for indirect or consequential damages.</p>
        </section>
        <section>
            <H>7. Changes, termination and law</H>
            <p>We may update these Terms and will indicate the date above. We may suspend accounts that breach these Terms. Governing law: {GOVERNING_LAW}.</p>
        </section>
        <section>
            <H>8. Contact</H>
            <p>Questions: <a className="text-primary hover:underline" href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>.</p>
        </section>
    </LegalLayout>
);
