import { BrandPanel } from "./_component/brand-panel";
import { LoginForm } from "./_component/login-form";

export default function LoginPage() {
  return (
    <main className="grid min-h-svh bg-[#f4f6f8] lg:grid-cols-[40.5%_1fr]">
      <BrandPanel />

      <section className="flex min-h-svh items-center justify-center px-6 py-12 sm:px-10">
        <LoginForm />
      </section>
    </main>
  );
}
