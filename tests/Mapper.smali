.class public LS;
.super Ljava/lang/Object;
.field public a:Ljava/lang/Object;
.field public b:Ljava/lang/Object;
.method public test(Z)Ljava/lang/Object;
.registers 5
if-eqz p1, :second
iget-object v2, p0, LS;->a:Ljava/lang/Object;
return-object v2
:second
iget-object v2, p0, LS;->b:Ljava/lang/Object;
return-object v2
.end method
