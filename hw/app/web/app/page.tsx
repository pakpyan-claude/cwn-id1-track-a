import { redirect } from "next/navigation";
import { homeFor } from "@/lib/session";
import { currentUser } from "./_lib/auth";

export default async function Home() {
  const user = await currentUser();
  redirect(user ? homeFor(user.role) : "/login");
}
