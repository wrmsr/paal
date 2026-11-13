.text
.balign 16
.globl f1
f1:
	endbr64
	movl $4294967295, %eax
	ret
/* end function f1 */

.text
.balign 16
.globl f2
f2:
	endbr64
	movl $8, %ecx
	movl $4294967040, %eax
	cltd
	idivl %ecx
	ret
/* end function f2 */

.text
.balign 16
.globl f3
f3:
	endbr64
	movl $7, %ecx
	movl $4294967284, %eax
	cltd
	idivl %ecx
	movl %edx, %eax
	ret
/* end function f3 */

.text
.balign 16
.globl f4
f4:
	endbr64
	movl $0, %eax
	ret
/* end function f4 */

.text
.balign 16
.globl f5
f5:
	endbr64
	movl $1, %eax
	shrl $0, %eax
	ret
/* end function f5 */

.text
.balign 16
.globl f6
f6:
	endbr64
	movl $7, %ecx
	movl $0, %eax
	movl $0, %edx
	divl %ecx
	movl %edx, %eax
	ret
/* end function f6 */

