import { BrandPanel } from "./_component/brand-panel";
import { SignInForm } from "./_component/signin-form";

export default function SignInPage() {
  return (
    <main className="grid min-h-svh bg-[#f4f6f8] lg:grid-cols-[40.5%_1fr]">
      <BrandPanel />

      <section className="flex min-h-svh items-center justify-center px-6 py-12 sm:px-10">
        <SignInForm />
      </section>
    </main>
  );
}
