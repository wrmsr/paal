.text
.balign 16
.globl _slt
_slt:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setl %al
	ret
/* end function slt */

.text
.balign 16
.globl _sle
_sle:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setle %al
	ret
/* end function sle */

.text
.balign 16
.globl _sgt
_sgt:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setg %al
	ret
/* end function sgt */

.text
.balign 16
.globl _sge
_sge:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setge %al
	ret
/* end function sge */

.text
.balign 16
.globl _ult
_ult:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setb %al
	ret
/* end function ult */

.text
.balign 16
.globl _ule
_ule:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setbe %al
	ret
/* end function ule */

.text
.balign 16
.globl _ugt
_ugt:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	seta %al
	ret
/* end function ugt */

.text
.balign 16
.globl _uge
_uge:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setae %al
	ret
/* end function uge */

.text
.balign 16
.globl _eq
_eq:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setz %al
	ret
/* end function eq */

.text
.balign 16
.globl _ne
_ne:
	endbr64
	cmpl %esi, %edi
	movl $0, %eax
	setnz %al
	ret
/* end function ne */

