import { Workspace } from "@/components/workspace";
import { QueryClientWrapper } from "@/components/providers/query-client-provider";

export default function HomePage() {
  return (
    <QueryClientWrapper>
      <Workspace />
    </QueryClientWrapper>
  );
}
