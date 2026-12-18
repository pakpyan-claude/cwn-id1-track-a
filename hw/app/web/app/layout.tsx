import type { Metadata } from "next";
import "./globals.css";
import BuildStamp from "./_components/BuildStamp";
import NavBar from "./_components/NavBar";
import { currentUser } from "./_lib/auth";

export const metadata: Metadata = {
  title: "CoolerCheck",
  description: "ตรวจนับเครื่องดื่มในตู้แช่",
  icons: { icon: "/logo.png" },
};

// Every page depends on the session cookie and the server clock.
export const dynamic = "force-dynamic";

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const user = await currentUser();
  return (
    <html lang="th">
      <body>
        <NavBar user={user} />
        <main>{children}</main>
        <BuildStamp />
      </body>
    </html>
  );
}
