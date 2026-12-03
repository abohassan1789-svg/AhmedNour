Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database

Private Sub btnEDIT_Click()
Me.btnNew.Enabled = False
Me.btnSave.Enabled = True
Me.BtnUndo.Enabled = True
Me.btnEDIT.Enabled = False
Me.t1.Enabled = True
Me.t1.Locked = False
Me.t2.Enabled = True
Me.t2.Locked = False
Me.t3.Enabled = True
Me.t3.Locked = False
Me.t4.Enabled = True
Me.t4.Locked = False
Me.t5.Enabled = True
Me.t5.Locked = False
Me.t6.Enabled = True
Me.t6.Locked = False
Me.t7.Enabled = True
Me.t7.Locked = False
Me.t8.Enabled = True
Me.t8.Locked = False
Me.T9.Enabled = True
Me.T9.Locked = False
Me.t10.Enabled = True
Me.t10.Locked = False
Me.t11.Enabled = True
Me.t11.Locked = False
Me.t12.Enabled = True
Me.t12.Locked = False




End Sub

Private Sub btnnew_Click()
Me.btnNew.Enabled = False
Me.btnSave.Enabled = True
Me.BtnUndo.Enabled = True
Me.btnEDIT.Enabled = False
Me.t1.Enabled = True
Me.t1.Locked = False
Me.t2.Enabled = True
Me.t2.Locked = False
Me.t3.Enabled = True
Me.t3.Locked = False
Me.t4.Enabled = True
Me.t4.Locked = False
Me.t5.Enabled = True
Me.t5.Locked = False



Me.t6.Enabled = True
Me.t6.Locked = False
Me.t7.Enabled = True
Me.t7.Locked = False
Me.t8.Enabled = True
Me.t8.Locked = False
Me.T9.Enabled = True
Me.T9.Locked = False
Me.t10.Enabled = True
Me.t10.Locked = False
Me.t11.Enabled = True
Me.t11.Locked = False

Me.t12.Enabled = True
Me.t12.Locked = False





DoCmd.GoToRecord , , acNewRec

End Sub

Private Sub btnSave_Click()

Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.t1.Enabled = False
Me.t1.Locked = True
Me.t2.Enabled = False
Me.t2.Locked = True
Me.t3.Enabled = False
Me.t3.Locked = True
Me.t4.Enabled = False
Me.t4.Locked = True
Me.t5.Enabled = False
Me.t5.Locked = True



Me.t6.Enabled = False
Me.t6.Locked = True
Me.t7.Enabled = False
Me.t7.Locked = True
Me.t8.Enabled = False
Me.t8.Locked = True
Me.T9.Enabled = False
Me.T9.Locked = True
Me.t10.Enabled = False
Me.t10.Locked = True
Me.t11.Enabled = False
Me.t11.Locked = True

Me.t12.Enabled = False
Me.t12.Locked = True





'Me.sr1.Requery

End Sub

Private Sub BtnUndo_Click()
Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.t1.Enabled = False
Me.t1.Locked = True
Me.t2.Enabled = False
Me.t2.Locked = True
Me.t3.Enabled = False
Me.t3.Locked = True
Me.t4.Enabled = False
Me.t4.Locked = True
Me.t5.Enabled = False
Me.t5.Locked = True
Me.t6.Enabled = False
Me.t6.Locked = True
Me.t7.Enabled = False
Me.t7.Locked = True
Me.t8.Enabled = False
Me.t8.Locked = True
Me.T9.Enabled = False
Me.T9.Locked = True
Me.t10.Enabled = False
Me.t10.Locked = True
Me.t11.Enabled = False
Me.t11.Locked = True

Me.t12.Enabled = False
Me.t12.Locked = True



Me.Undo
End Sub

Private Sub C1_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub Command176_Click()
If MsgBox("هل تريد  حذف الحركة ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
         


  
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "تأكد من البيانات"
       End If
End Sub
















Private Sub Command291_Click()
DoCmd.Requery
End Sub





Private Sub sr2_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub sr3_AfterUpdate()
DoCmd.Requery
End Sub



Private Sub t2_DblClick(Cancel As Integer)
DoCmd.OpenForm "d3"
End Sub