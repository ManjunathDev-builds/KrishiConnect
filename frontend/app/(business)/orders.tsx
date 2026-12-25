import React from "react";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { OrderListView } from "@/components/orders/OrderListView";

export default function BusinessOrdersScreen() {
  return (
    <RoleGuard allowedRole="business">
      <OrderListView title="B2B Purchase Orders" />
    </RoleGuard>
  );
}
