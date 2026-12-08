import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Logo } from '@/components/Logo';
import { PRODUCT_NAME } from '@/legal';

export const LegalFooterLinks = ({ className = '' }: { className?: string }) => (
    <nav className={`flex items-center gap-4 ${className}`}>
        <Link to="/terms" className="hover:text-primary transition-colors">Terms</Link>
        <Link to="/privacy" className="hover:text-primary transition-colors">Privacy</Link>
        <Link to="/support" className="hover:text-primary transition-colors">Support</Link>
    </nav>
);

export const LegalLayout = ({ title, children }: { title: string; children: React.ReactNode }) => {
    const navigate = useNavigate();
    return (
        <div className="min-h-screen bg-background flex flex-col">
            <header className="border-b sticky top-0 bg-background/95 backdrop-blur z-50">
                <div className="container mx-auto px-4 h-16 flex items-center justify-between">
                    <div className="flex items-center gap-2 cursor-pointer" onClick={() => navigate('/')}>
                        <Logo className="h-8 w-auto text-primary" />
                        <span className="font-bold text-lg">{PRODUCT_NAME}</span>
                    </div>
                    <Button variant="ghost" size="sm" onClick={() => navigate(-1)} className="gap-2">
                        <ArrowLeft className="h-4 w-4" />
                        Back
                    </Button>
                </div>
            </header>
            <main className="flex-1 py-12">
                <div className="container mx-auto px-4 max-w-3xl">
                    <h1 className="text-4xl font-bold mb-8">{title}</h1>
                    <div className="space-y-8 text-foreground">{children}</div>
                </div>
            </main>
            <footer className="border-t py-8 text-muted-foreground text-sm">
                <div className="container mx-auto px-4 flex flex-col md:flex-row items-center justify-between gap-4">
                    <p>&copy; {new Date().getFullYear()} {PRODUCT_NAME}. All rights reserved.</p>
                    <LegalFooterLinks />
                </div>
            </footer>
        </div>
    );
};
