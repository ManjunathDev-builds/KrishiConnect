import React from "react";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { OrderListView } from "@/components/orders/OrderListView";

export default function ConsumerOrdersScreen() {
  return (
    <RoleGuard allowedRole="consumer">
      <OrderListView title="My Orders" />
    </RoleGuard>
  );
}
