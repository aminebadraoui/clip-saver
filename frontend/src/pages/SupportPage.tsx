import { LegalLayout } from '@/components/LegalLayout';
import { PRODUCT_NAME, SUPPORT_EMAIL } from '@/legal';

export const SupportPage = () => (
    <LegalLayout title="Support">
        <p>Need help with {PRODUCT_NAME}, your account or billing? Email us and we will get back to you.</p>
        <p>
            <a className="text-primary hover:underline text-lg" href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>
        </p>
        <p className="text-muted-foreground text-sm">
            Please include the email address of your account and a short description of the problem.
        </p>
    </LegalLayout>
);
