.text
.balign 16
.globl shr
shr:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	subw t0, a1, a2
	sw t0, 0(a0)
	srlw t0, a3, a4
	bnez t0, .L2
	li a0, 2
	j .L3
.L2:
	li a0, 1
.L3:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type shr, @function
.size shr, .-shr
/* end function shr */

.text
.balign 16
.globl sar
sar:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	subw t0, a1, a2
	sw t0, 0(a0)
	sraw t0, a3, a4
	bnez t0, .L6
	li a0, 2
	j .L7
.L6:
	li a0, 1
.L7:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type sar, @function
.size sar, .-sar
/* end function sar */

.text
.balign 16
.globl shll
shll:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	sub t0, a1, a2
	sd t0, 0(a0)
	sext.w t0, a4
	sll t0, a3, t0
	xor t0, t0, 0
	snez t0, t0
	bnez t0, .L10
	li a0, 2
	j .L11
.L10:
	li a0, 1
.L11:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type shll, @function
.size shll, .-shll
/* end function shll */

.text
.balign 16
.globl zero
zero:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	subw t0, a1, a2
	sw t0, 0(a0)
	srlw t0, a3, a4
	bnez t0, .L14
	li a0, 2
	j .L15
.L14:
	li a0, 1
.L15:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type zero, @function
.size zero, .-zero
/* end function zero */

.text
.balign 16
.globl con
con:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	subw t0, a1, a2
	sw t0, 0(a0)
	srlw t0, a3, 3
	bnez t0, .L18
	li a0, 2
	j .L19
.L18:
	li a0, 1
.L19:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type con, @function
.size con, .-con
/* end function con */

.section .note.GNU-stack,"",@progbits
