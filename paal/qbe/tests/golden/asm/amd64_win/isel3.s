.text
.balign 16
.globl slt
slt:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setl %al
	ret
/* end function slt */

.text
.balign 16
.globl sle
sle:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setle %al
	ret
/* end function sle */

.text
.balign 16
.globl sgt
sgt:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setg %al
	ret
/* end function sgt */

.text
.balign 16
.globl sge
sge:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setge %al
	ret
/* end function sge */

.text
.balign 16
.globl ult
ult:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setb %al
	ret
/* end function ult */

.text
.balign 16
.globl ule
ule:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setbe %al
	ret
/* end function ule */

.text
.balign 16
.globl ugt
ugt:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	seta %al
	ret
/* end function ugt */

.text
.balign 16
.globl uge
uge:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setae %al
	ret
/* end function uge */

.text
.balign 16
.globl eq
eq:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setz %al
	ret
/* end function eq */

.text
.balign 16
.globl ne
ne:
	endbr64
	cmpl %edx, %ecx
	movl $0, %eax
	setnz %al
	ret
/* end function ne */

